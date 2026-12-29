"""Owner console HTTP server: static UI plus a JSON API over one instance file (API_CONTRACTS.md §6).

Security controls (SYSTEM_ARCHITECTURE.md §5):
- binds 127.0.0.1 only; there is no option to choose another address;
- a per-start session token, sent by the page as `Authorization: Bearer`, compared in constant time;
- Host must name the loopback address and port (DNS-rebinding defence), and any Origin must match it;
- POST bodies are JSON objects of at most 4 KiB (8 KiB for research questions and monitor topics, so 2000 CJK
  characters fit); GET carries no body;
- strict CSP, nosniff, no-referrer, no-store on every response, error pages included; no access logs.
Every request opens its own connection, expires due evidence first, and closes it afterwards.
"""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import hashlib
import hmac
import json
from pathlib import Path
import re
import secrets
import sqlite3
import sys
import threading
import time
from uuid import uuid4
from urllib.parse import parse_qs, unquote, urlsplit

from .request_helpers import fields as _fields, integer as _int, number as _number, query as _query
from ..instance import (approvals, beliefs, checkpoints, datasets, evidence, executive, governance, graphs, memory,
                        recall, store)
from ..instance.errors import Conflict, InstanceError, NotFound, ValidationError
from .. import presence
from ..webcortex import state as wstate
from ..rest import observe
from ..webcortex.types import MODES, TASK_STATES, TERMINAL_STATES

BIND = "127.0.0.1"
DEFAULT_PORT = 8766
CONSOLE_HOST = "neurosf.localhost"
MAX_BODY = 4096
MAX_TEXT_BODY = 8192          # POST /api/web/tasks and /api/web/monitors: objective or topic of 2000 characters
TEXT_ROUTES = ("/api/web/tasks", "/api/web/monitors", "/api/artifacts/make")   # the last: lane U, ADR-079
MAX_ID = 2**63 - 1             # SQLite INTEGER range: a larger id cannot exist
SWEEP_EVERY = 60.0             # seconds between expiry sweeps triggered by GET requests
GET_SWEEP_BUSY_MS = 200        # a GET never waits longer than this for the write lock
POST_BUSY_MS = 2000
WEB = Path(__file__).resolve().parent / "web"
ICON = (WEB.parent.parent / "pocket" / "web" / "icon.svg").read_bytes()   # the brain logo, as Pocket's app icon
ASSETS = {"/": ("index.html", "text/html; charset=utf-8"),
          "/console.css": ("console.css", "text/css; charset=utf-8"),
          "/console.js": ("console.js", "text/javascript; charset=utf-8")}
# Presence Cortex browser modules, theme and the dev gallery (absolute paths; docs/presence/).
ASSETS.update(presence.assets(presence.CONSOLE))
ASSETS["/presence/gallery"] = ASSETS.pop("/presence/gallery.html")
# Voice Cortex browser modules (absolute paths; docs/voice/COGNITIVE_VOICE_BRIDGE.md).
from ..voice import assets as voice_assets  # noqa: E402
ASSETS.update(voice_assets())
# The "Made and kept" view (OMNIMIND lane U, ADR-079): its module, and lane G2's explorable runtime and stylesheet as
# first-party files (the same bytes the explorable documents inline, pinned by hash in check/explorable.py).
from . import artifacts as artifact_view  # noqa: E402
ASSETS["/artifacts.mjs"] = ("artifacts.mjs", "text/javascript; charset=utf-8")
# the console's adapter for the shared ask box (PRESENCE_ARCHITECTURE §7.3)
ASSETS["/ask-console.mjs"] = ("ask-console.mjs", "text/javascript; charset=utf-8")
ASSETS["/history.mjs"] = ("history.mjs", "text/javascript; charset=utf-8")   # Research history's item (LIVING S3b, ADR-120)
ASSETS["/sleep.mjs"] = ("sleep.mjs", "text/javascript; charset=utf-8")   # the Growth view's Sleep card (GET /api/sleep)
ASSETS["/rest.mjs"] = ("rest.mjs", "text/javascript; charset=utf-8")   # the Growth view's Rest card (GET /api/rest)
# The Workspace presenter (PRESENCE package 5B; docs/ui/PRESENCE_ARCHITECTURE.md section 8): its registry and styles.
ASSETS["/workspace.mjs"] = ("workspace.mjs", "text/javascript; charset=utf-8")
ASSETS["/workspace.css"] = ("workspace.css", "text/css; charset=utf-8")
ASSETS["/artifacts/explorable.mjs"] = (str(WEB.parent.parent / "artifacts" / "web" / "explorable.mjs"),
                                       "text/javascript; charset=utf-8")
ASSETS["/artifacts/explorable.css"] = (str(WEB.parent.parent / "artifacts" / "web" / "explorable.css"),
                                       "text/css; charset=utf-8")
HEADERS = {
    "Cache-Control": "no-store", "Referrer-Policy": "no-referrer", "X-Content-Type-Options": "nosniff",
    # microphone=(self): the voice panel captures audio only after the owner's consent and an explicit mic-on.
    "Cross-Origin-Resource-Policy": "same-origin", "Permissions-Policy": "camera=(), microphone=(self), geolocation=()",
    "Content-Security-Policy": ("default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; "
                                "img-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'"),
}
LOOK_UP = "research.look_up"     # instance/approvals.py: the look-up a reply offers, shown before it goes
FORGET = {"evidence": governance.forget_evidence, "epoch": governance.forget_epoch,
          "partner": governance.forget_partner, "camera": governance.forget_camera,
          "consolidated": governance.forget_consolidated, "dataset": governance.forget_dataset}
FORGET_BY_NUMBER = ("dataset", "consolidated")      # the target is an id or a seq, the others take a name


# ---- request helpers: console/request_helpers.py (shared with console/artifacts.py, no import cycle) ----

# ---- route handlers: (ctx, params, query, body) -> JSON value -----------------------------------------

def _inventory(c, p, q, b):
    q = _query(q, ("measure", "self"))
    measure = q.get("measure") in ("1", "true")   # the overview asks; the header, reloaded
    # after every teaching action, does not
    out = {**store.inventory(c.db), "regulation": store.regulation(c.db, c.path, measure=measure)}
    if measure:     # the overview (Wave 4 lane D): damaged saved instance and voice settings, as `nsf config` lists them
        from ..inference import config as model_config
        from ..voice import config as voice_config
        out["setting_problems"] = store.setting_problems(c.db) + voice_config.problems(c.db) + \
            model_config.problems(c.db)
    if q.get("self") in ("1", "true"):        # kept for older pages; the console asks GET /api/self (review1 A1)
        out |= _self_record(c)
    return out


def _self_record(c) -> dict:
    """{"self", "self_short"}; {"self": None, "self_error"} when the record cannot be built at all (each of its
    fields already reports its own failure: self_description._guarded)."""
    from .. import self_description
    try:
        # The MCS section (`development`) is not built for the page (it lists every field of the record): the console
        # view of it is Wave 6 (docs/mcs/ARCHITECTURE.md 15).
        record = self_description.build(c.db, c.path, c.now, development=False)
        return {"self": record, "self_short": self_description.short(record)}
    except Exception as exc:                  # noqa: BLE001 - the overview shows that it could not be read
        return {"self": None, "self_short": None,
                "self_error": f"the self-description could not be built ({type(exc).__name__})"}


def _self(c, p, q, b):
    """The self-description record (ADR-053) in its own request, so the header and the overview's other panels never
    depend on it (review1 A1); computed on request, read-only."""
    _query(q, ())
    return {"state_version": store.state_version(c.db)} | _self_record(c)


def _imagined(c, p, q, b):
    """Imagined records (instance/imagined.py), read-only and labelled "imagined, not evidence": simulations,
    speculations and inferences the system produced itself, never evidence. ?kind= filters, ?limit= (1-100)."""
    from ..instance import imagined
    q = _query(q, ("kind", "limit"))
    limit = _number(q.get("limit", "30"), "limit", int)
    if not 1 <= limit <= 100:
        raise ValidationError("limit must be between 1 and 100")
    return imagined.listing(c.db, c.now, kind=q.get("kind") or None, limit=limit)


def _epochs(c, p, q, b):
    rows = c.db.execute(
        "SELECT e.name, e.created_at, e.note, count(v.seq), coalesce(sum(v.consent='learn'),0), "
        "coalesce(sum(v.consent='memory_only'),0), coalesce(sum(v.retention='promoted'),0), "
        "(SELECT count(*) FROM tombstones t WHERE t.epoch=e.name), "
        "(SELECT context FROM epoch_contexts c WHERE c.epoch=e.name), "
        "(SELECT count(*) FROM epoch_streams s WHERE s.epoch=e.name), "
        "(SELECT count(*) FROM evidence_consolidated k WHERE k.epoch=e.name) "
        "FROM epochs e LEFT JOIN evidence v ON v.epoch=e.name GROUP BY e.name ORDER BY e.created_at, e.name")
    # "evidence", "learning", "memory_only" and "promoted" count events in the journal; "consolidated" (absent while
    # zero) counts what expired learning events left (ADR-044), which beliefs also read.
    keys = ("name", "created_at", "note", "evidence", "learning", "memory_only", "promoted", "forgotten", "context",
            "streams", "consolidated")
    return [{key: value for key, value in zip(keys, row) if key != "consolidated" or value} for row in rows]


def _start_epoch(c, p, q, b):
    _fields(b, ("name",), ("note", "context"))
    return evidence.start_epoch(c.db, b["name"], c.now, b.get("note"), b.get("context"))


def _explain(c, p, q, b):
    return beliefs.explain(c.db, p[0])


def _decision(c, p, q, b):
    return executive.decide(c.db, p[0], c.now, record=False, path=c.path)


def _decide(c, p, q, b):
    _fields(b)
    return executive.decide(c.db, p[0], c.now, record=True, path=c.path)


def _evidence(c, p, q, b):
    q = _query(q, ("channel", "root", "limit"))
    return evidence.list_evidence(c.db, p[0], channel=q.get("channel") or None, root=q.get("root") or None,
                                  limit=_number(q.get("limit", "500"), "limit", int))


def _observe(c, p, q, b):
    return evidence.observe(c.db, b, c.now, path=c.path)


def _pending(c, p, q, b):
    q = _query(q, ("epoch", "all"))
    out = executive.pending(c.db, epoch=q.get("epoch") or None, include_resolved=q.get("all") in ("1", "true"))
    # ADR-065 (Wave 4 lane D): an open question about a knowledge item (a candidate or a contradiction) carries the
    # item's caution; display only, computed for this view
    asked, contested = {}, {}
    for row in out:
        scope = str(row.get("scope") or "")
        if row.get("resolved_at") is None and scope.startswith("web:knowledge:") and scope[14:].isdigit():
            asked[row["id"]] = int(scope[14:])
        elif row.get("resolved_at") is None and scope.startswith("web:contested:") and scope.count(":") == 3:
            contested[row["id"]] = scope.split(":")[2]
    if (asked or contested) and wstate.has_tables(c.db):
        from ..instance.errors import NotFound
        from ..webcortex import caution, knowledge
        items = {}
        for kid in sorted(set(asked.values())):
            try:
                items[kid] = knowledge.row(c.db, kid)
            except NotFound:
                continue
        sides, cautions = caution.for_pending(c.db, contested, list(items.values()))  # one bound for the whole view
        for row in out:
            if row["id"] in contested:
                row["caution_sides"] = sides.get(row["id"])
        shown = dict(zip(items, cautions))
        for row in out:
            if asked.get(row["id"]) in shown:
                row["caution"] = shown[asked[row["id"]]]
    for row in out:     # an open question of a type of approval offers "Skip the approval on these going forward"
        offer = approvals.offered(c.db, approvals.type_of_question(c.db, row["id"], row["scope"])) \
            if row.get("resolved_at") is None else None
        if offer:
            row["approval"] = offer
    return out


def _resolve(c, p, q, b):
    _fields(b, ("resolution",), ("confirm", "skip_forward"))
    confirm = b.get("confirm")
    if "confirm" in b and not isinstance(confirm, bool):
        raise ValidationError("confirm must be true or false")
    if "skip_forward" in b and not isinstance(b["skip_forward"], bool):
        raise ValidationError("skip_forward must be true or false")
    return executive.resolve(c.db, int(p[0]), b["resolution"], c.now, confirm=confirm,
                             skip_forward=b.get("skip_forward", False), surface="console")


def _approvals(c, p, q, b):
    _query(q, ())
    return {"approvals": approvals.listing(c.db), "label": approvals.SKIP_LABEL, "allowed": approvals.ALLOWED}


def _approvals_set(c, p, q, b):
    """The owner's choice for one type of approval, from the console (Autonomy, or the option on a confirmation)."""
    _fields(b, ("type", "skip"))
    approvals.choose(c.db, b["type"], b["skip"], "console", c.now)
    return _approvals(c, p, {}, {})


def _match(c, p, q, b):
    q = _query(q, ("last",))
    return beliefs.match_epochs(c.db, p[0], last=_number(q.get("last", str(beliefs.MATCH_EVENTS)), "last", int))


def _forget(c, p, q, b):
    _fields(b, ("kind", "target"))
    if b["kind"] not in FORGET:
        raise ValidationError("kind must be one of " + ", ".join(FORGET))
    target = _int(b["target"], "target") if b["kind"] in FORGET_BY_NUMBER else b["target"]
    if b["kind"] not in FORGET_BY_NUMBER and not isinstance(target, str):
        raise ValidationError("target must be a string")
    from ..instance import forgetting
    result = FORGET[b["kind"]](c.db, target, c.now)
    if isinstance(result, dict) and result.get("status") == "forgotten":
        forgetting.reach(c.db, c.now)              # an archive an expiry left stale may hold it too
    settled = forgetting.settle(c.db, c.now)       # every archive that holds it, at once (WEB-20)
    return result if not settled else {k: v for k, v in result.items() if k != "next_steps"} | settled


def _promote_evidence(c, p, q, b):
    _fields(b, ("id",))
    if not isinstance(b["id"], str):
        raise ValidationError("id must be a string")
    return governance.promote(c.db, b["id"], c.now)


def _graphs(c, p, q, b):
    q = _query(q, ("context",))
    return graphs.listing(c.db, q.get("context") or None)


def _graph(c, p, q, b):
    return graphs.show(c.db, int(p[0]))


def _graph_learn(c, p, q, b):
    _fields(b, ("context", "train", "validation"))
    revision = graphs.learn(c.db, b["context"], c.now, train=_int(b["train"], "train"),
                            validation=_int(b["validation"], "validation"), holder=f"console:{uuid4()}")
    return {"revision_id": revision}


def _graph_evaluate(c, p, q, b):
    _fields(b)
    return graphs.evaluate(c.db, int(p[0]), c.now)


def _graph_promote(c, p, q, b):
    _fields(b)
    return graphs.promote(c.db, int(p[0]), c.now)


def _graph_reject(c, p, q, b):
    _fields(b, ("reason",))
    return graphs.reject(c.db, int(p[0]), c.now, b["reason"])


def _coactivation(c, p, q, b):
    _fields(b, ("dataset_id",), ("lags", "top"))
    lags = b.get("lags", list(graphs.COACTIVATION_LAGS))
    if not isinstance(lags, list) or not lags or not all(isinstance(x, int) and not isinstance(x, bool) for x in lags):
        raise ValidationError("lags must be a non-empty list of integers")
    top = _int(b.get("top", 20), "top")
    return graphs.functional_map(c.db, _int(b["dataset_id"], "dataset_id"), c.now, lags=lags, top=top)


def _datasets(c, p, q, b):
    q = _query(q, ("context",))
    return datasets.listing(c.db, q.get("context") or None)


def _simulate(c, p, q, b):
    _fields(b, ("context", "seed"), ("world",))
    return datasets.simulate(c.db, b["context"], c.now, seed=b["seed"], world=b.get("world", "a"))


def _recall(c, p, q, b):
    _fields(b, ("dataset_id",), ("contexts",))
    contexts = b.get("contexts")
    if contexts is not None and (not isinstance(contexts, list) or not all(isinstance(x, str) for x in contexts)):
        raise ValidationError("contexts must be a list of context names")
    return recall.run(c.db, _int(b["dataset_id"], "dataset_id"), c.now, contexts=contexts or None, record=True)


def _checkpoints(c, p, q, b):
    return checkpoints.listing(c.db)


def _checkpoint_create(c, p, q, b):
    _fields(b, (), ("policy",))
    return checkpoints.create(c.db, c.path, checkpoints.default_dir(c.path), c.now, policy=b.get("policy", "cold"))


def _checkpoint_prune(c, p, q, b):
    _fields(b, ("keep",))
    return checkpoints.prune(c.db, c.now, _int(b["keep"], "keep"), db_path=c.path)


def _checkpoint_rebuild(c, p, q, b):
    _fields(b, (), ("keep", "policy"))
    return checkpoints.rebuild_stale(c.db, c.path, checkpoints.default_dir(c.path), c.now,
                                     policy=b.get("policy", "cold"), keep=_int(b.get("keep", 7), "keep"))


def _checkpoint_verify(c, p, q, b):
    _fields(b)
    return checkpoints.verify(c.db, int(p[0]), c.now)


DOWNLOAD_MOST = 1 << 30       # an archive larger than this is copied by hand from its folder (the page says where)


def _checkpoint_download(c, p, q, b):
    """GET /api/checkpoints/<id>/download (Day 1 package 6): the archive's bytes, only for a valid checkpoint whose file
    still has the hash it was registered with. A stale one (made before something was forgotten, so it may still hold
    it) is refused: the page offers to make a new one. The page names the file (a number and a date only)."""
    from .artifacts import Raw
    _query(q, ())
    row = next((r for r in checkpoints.listing(c.db) if r["id"] == int(p[0])), None)
    if row is None:
        raise NotFound(f"There is no checkpoint {p[0]}.")
    if row["status"] != "valid":
        raise Conflict("This checkpoint was made before something was forgotten, or its file is gone, so it is not "
                       "offered for download. Make a new checkpoint and download that one.")
    path = Path(row["path"])
    own = {checkpoints.default_dir(c.path).resolve(), (Path(c.path).parent / "checkpoints").resolve()}
    if path.resolve().parent not in own:        # only an archive in the individual's own checkpoint folder
        raise Conflict(f"This archive lies outside this individual's checkpoint folder; copy it from {path.parent}.")
    if not path.is_file() or path.stat().st_size > DOWNLOAD_MOST:
        raise Conflict(f"This archive is too large or missing for a download here; copy it from {path.parent}.")
    body = path.read_bytes()
    if hashlib.sha256(body).hexdigest() != row["sha256"]:
        raise Conflict("This archive no longer matches what was written, so it is not offered. Make a new checkpoint.")
    return Raw(body, "application/octet-stream")


def _install(c, p, q, b):
    """The Update or remove page: the version this console runs (the page says the rest; nothing is removed from it)."""
    from .. import __version__
    _query(q, ())
    return {"version": __version__}


def _trash(c, p, q, b):
    """The Trash page: what is in the trash of the folders allowed now, and the files a task wrote over that can be put
    back. Through nervous/cli.py's page functions: names only, never paths, come from the page."""
    from ..nervous import cli as nervous_cli
    _query(q, ())
    return nervous_cli.page_trash(c.db)


def _trash_restore(c, p, q, b):
    from ..nervous import cli as nervous_cli
    _fields(b, ("entry",))
    try:
        return nervous_cli.page_restore(c.db, b["entry"], c.now)
    except nervous_cli.Refused as refused:
        raise Conflict(f"Not restored: {refused}.") from None


def _trash_put_back(c, p, q, b):
    from ..nervous import cli as nervous_cli
    _fields(b, ("capture",))
    try:
        return nervous_cli.page_put_back(c.db, b["capture"], c.now)
    except nervous_cli.Refused as refused:
        raise Conflict(f"Not put back: {refused}.") from None


def _memory(c, p, q, b):
    q = _query(q, ("kind", "id", "epoch", "context", "channel", "root", "since", "until", "limit"))
    if "kind" not in q:
        raise ValidationError("kind is required (one of " + ", ".join(memory.KINDS) + ")")
    filters = {k: q.get(k) or None for k in ("id", "epoch", "context", "channel", "root")}
    return memory.retrieve(c.db, q["kind"], **filters, since=_number(q.get("since"), "since"),
                           until=_number(q.get("until"), "until"), limit=_number(q.get("limit", "100"), "limit", int))


# ---- Web Cortex (ARCHITECTURE.md §4.5): research tasks, knowledge, monitors, switches --------------------------

UUID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
WEB_SWITCHES = ("enabled", "autonomous", "pocket_research", "browser_rendering", "pocket_recent")
WORKER_POLL = 5.0      # seconds between idle polls of the opt-in embedded worker (as `nsf web work`)
WORKER_RETRY = 5.0     # first back-off after an unexpected worker error; doubles per consecutive error
WORKER_RETRY_MAX = 60.0


def _task_id(text):
    if not UUID.match(text):
        raise ValidationError("task id must be a lowercase UUID")
    return text


def _note(b):
    note = b.get("note", "")
    if not isinstance(note, str) or len(note) > 1024:
        raise ValidationError("note must be a string of at most 1024 characters")
    return note


def _web_config(cfg):
    return {**{k: getattr(cfg, k) for k in WEB_SWITCHES}, "providers": list(cfg.providers),
            "engines": list(cfg.engines), "openwebsearch_url": cfg.openwebsearch_url}


def _provider_health(db, cfg, now):
    """Provider and engine health as last persisted by a run (procedural memory); no network call is made."""
    from ..webcortex import search
    registry = search.ProviderRegistry([], clock=lambda: now)
    registry.load_state(wstate.load_strategies(db))
    seen = {row["provider"] for row in registry.status()}
    rows = [{k: row.get(k) for k in ("name", "provider", "engine", "state", "health", "successes", "failures",
                                     "last_error", "last_ok_at", "last_failure_at", "since_ok", "p50_latency")}
            for row in registry.status()]
    rows += [{"name": name, "provider": name, "engine": None, "state": "unused", "health": "unused", "successes": 0,
              "failures": 0, "last_error": None, "last_ok_at": None, "last_failure_at": None, "since_ok": None,
              "p50_latency": None} for name in cfg.providers if name not in seen]
    # The keyed provider is always disclosed (ADR-034 amendment 1): its key is "configured" or not (never shown),
    # and a rate limit, today's cap or an unusable key file decide its health before the breaker does.
    from ..webcortex.providers import brave, daily_cap
    keyed = brave.status(daily_cap=daily_cap(cfg, "brave"),
                         stored=next((r for r in rows if r["name"] == "brave"), None), clock=lambda: now)
    row = next((r for r in rows if r["name"] == "brave"), None)
    if row is None:
        row = {"name": "brave", "provider": "brave", "engine": None, "state": "unused", "health": "unused",
               "successes": 0, "failures": 0, "last_error": None, "last_ok_at": None, "last_failure_at": None,
               "since_ok": None, "p50_latency": None}
        rows.append(row)
    if keyed["state"] in ("unconfigured", "off", "rate_limited") or keyed["key"] == "insecure":
        row["health"] = keyed["state"]
    row.update({"key": keyed["key"], "daily_cap": keyed["daily_cap"], "used_today": keyed["used_today"],
                "rate_limited_until": keyed["rate_limited_until"], "rate_limit_reason": keyed.get("rate_limit_reason"),
                "last_error": row["last_error"] or keyed["last_error"],
                "last_ok_at": row["last_ok_at"] or keyed["last_ok_at"]})
    return sorted(rows, key=lambda r: r["name"])


def _web_status(c, p, q, b):
    """The Research view's status. `actions`: whether the console may ask for an action task now
    (orchestrator.actions_open for origin console: a live grant, the action settings readable and not halted); the ask
    box then sends a question with web access off too, and the server takes it only when it is an action (owner
    decision D-N7). `talk`: whether conversation can answer here (dialogue/turn.py available); the ask box then sends
    with web access off too, and only a question for research meets web access's own refusal."""
    from ..dialogue import turn
    from ..webcortex import curiosity, orchestrator, services
    cfg = wstate.get_config(c.db)
    counts = dict(c.db.execute("SELECT status, count(*) FROM web_tasks GROUP BY status").fetchall())
    cache = None
    path = services.cache_path(c.path)
    if path.exists():
        from ..webcortex.cache import PublicCache
        public = PublicCache(path)
        try:
            cache = {k: v for k, v in public.stats().items() if k != "path"}
        finally:
            public.close()
    worker = c.server.worker if c.server is not None else None
    return {"config": _web_config(cfg), "providers": _provider_health(c.db, cfg, c.now), "cache": cache,
            "tasks": counts, "active": sum(n for s, n in counts.items() if s not in TERMINAL_STATES),
            "curiosity": [x for x in curiosity.rank(c.db, c.now, limit=5) if not x["excluded"]][:5]
            if cfg.enabled else None,
            "worker": _worker_view(c, worker),
            "modes": list(MODES), "memory": wstate.counts(c.db),
            "actions": orchestrator.actions_open(c.db, c.now, origin="console"),
            "talk": turn.available(c.db),
            "problems": wstate.setting_problems(c.db)}          # review3b N8: damaged saved settings, as the CLI


def _worker_view(c, worker) -> dict:
    """The research worker: the console's own (--web-worker) or any other on this database (its heartbeat,
    scheduler.worker_status); `alive` false says plainly that no worker runs (R6 setup h)."""
    from ..webcortex import scheduler
    beat = scheduler.worker_status(c.path)
    embedded = bool(worker and worker.is_alive())
    alive = embedded or beat["running"]
    return {"embedded": worker is not None, "running": embedded, "alive": alive, "beat_at": beat["beat_at"],
            "note": None if alive else beat["note"]}


def _web_config_set(c, p, q, b):
    _fields(b, (), WEB_SWITCHES)
    cfg = wstate.set_config(c.db, b, c.now, by="owner:console")
    if "autonomous" in b:     # the owner's switch is recorded (D4), an off too when it was off already: setup then
        # keeps it off
        from ..webcortex import autonomy
        autonomy.record_switch(c.db, bool(b["autonomous"]), c.now, by="owner:console")
    return {"config": _web_config(cfg)}


def _web_autonomy(c, p, q, b):
    """Controlled autonomy (D4): switch and enable record, both daily budgets, policy, recent decisions and the
    current ranking (chosen candidates with their signals, and refused ones with the reason)."""
    from ..webcortex import autonomy
    out = autonomy.status(c.db, c.now)
    out["candidates"] = autonomy.candidates(c.db, c.now, limit=5) if wstate.get_config(c.db).enabled else None
    return out


def _web_autonomy_set(c, p, q, b):
    """{"enabled": bool} and/or policy changes (autonomous_daily, user_daily, prices_usd, min_gain, idle_interval,
    cooldown)."""
    from ..webcortex import autonomy
    _fields(b, (), ("enabled",) + tuple(autonomy.DEFAULTS))
    changes = {k: v for k, v in b.items() if k != "enabled"}
    if changes:
        autonomy.set_policy(c.db, changes, c.now)
    if "enabled" in b:
        if not isinstance(b["enabled"], bool):
            raise ValidationError("enabled must be true or false")
        (autonomy.enable if b["enabled"] else autonomy.disable)(c.db, c.now, by="owner:console")
    return autonomy.status(c.db, c.now)


def _web_nodes(c, p, q, b):
    """Research nodes (ADR-042 draft): enrolled, needing re-enrolment or revoked, each with its key algorithm and
    fingerprint; enrolments attested by a device and waiting for the owner; and this Spark's own key fingerprint
    (the one devices pin at pairing), when the Pocket bridge has created it next to this instance."""
    from ..webcortex import nodes, signing
    key = signing.key_path(c.path)
    try:
        spark = signing.SparkKey.load_or_create(key).pin() if key.is_file() else None
    except (OSError, ValueError):
        spark = None
    return {"nodes": nodes.listing(c.db), "pending": nodes.pending(c.db, c.now), "spark": spark}


def _web_nodes_set(c, p, q, b):
    """{"action": "enrol", "fingerprint", "label"}: the owner compared the fingerprint with the device and enrols
    it under that name; {"action": "reject", "fingerprint"}; {"action": "revoke", "label"} deletes its key."""
    from ..instance.errors import NotFound
    from ..webcortex import nodes
    action = b.get("action")
    _fields(b, ("action",) + {"enrol": ("fingerprint", "label"), "reject": ("fingerprint",),
                              "revoke": ("label",)}.get(action, ()))
    if action == "enrol":
        if not isinstance(b["fingerprint"], str):
            raise ValidationError("fingerprint must be a string")
        nodes.approve(c.db, b["fingerprint"], b["label"], c.now, by="owner:console")
    elif action == "reject":
        if not isinstance(b["fingerprint"], str) or not nodes.reject(c.db, b["fingerprint"], c.now):
            raise NotFound("no pending enrolment has that fingerprint")
    elif action == "revoke":
        if not isinstance(b["label"], str) or not nodes.revoke(c.db, b["label"], c.now):
            raise NotFound("no enrolled node has that name")
    else:
        raise ValidationError("action must be enrol, reject or revoke")
    return _web_nodes(c, p, q, b)


def _web_tasks(c, p, q, b):
    from ..webcortex import orchestrator
    q = _query(q, ("status", "limit"))
    status = q.get("status") or None
    if status is not None and status not in TASK_STATES:
        raise ValidationError("status must be one of " + ", ".join(TASK_STATES))
    limit = _number(q.get("limit", "50"), "limit", int)
    if not 1 <= limit <= 500:
        raise ValidationError("limit must be between 1 and 500")
    return orchestrator.listing(c.db, status=status, limit=limit)


def _deadline_preview(c, p, q, b):
    from . import deadlines
    _fields(b, ("objective",))
    return deadlines.preview(c.db, b["objective"]) or {"choices": []}


def _deadline(c, p, q, b):
    from . import deadlines
    _fields(b, ("objective", "id", "version", "project", "source", "date", "confirm"))
    return deadlines.resolve(c.db, b, c.now)


def _web_submit(c, p, q, b):
    """A question from the Research view. Besides queueing a research task it may answer, with `kind`:
    - "history": a question about how the individual's own understanding changed (auto mode) is answered from the
      stored record (evolution.changes); `research` is the body that queues a fresh web run instead (T1-04);
    - "clarify": a follow-up ("Is that version secure?") with no earlier question in this console session to take
      its subject from (`previous`, the session's last question, kept by the page only) (T1-10);
    - "refused": the privacy screen found private data; nothing was sent anywhere (a normal outcome, not an HTTP
      error: T1-20);
    - "talk": conversation answered it (_talked, dialogue/turn.py): nothing was looked up and nothing was queued.
    A follow-up resolved from `previous` queues the rewritten question and says so in `resolved_followup`."""
    from ..webcortex import evolution, intent, orchestrator
    _fields(b, ("objective",), ("mode", "authorization", "previous", "route", "saying"))
    mode, objective, previous = b.get("mode"), b["objective"], b.get("previous")
    if b.get("saying") is not None and not (isinstance(b["saying"], str) and _SAYING_ID.fullmatch(b["saying"])):
        raise ValidationError("saying must be 8 to 64 letters, digits, '-' or '_'")
    if previous is not None and (not isinstance(previous, str) or len(previous) > 2000):
        raise ValidationError("previous must be a string of at most 2000 characters")
    if b.get("route") not in (None, "research"):
        raise ValidationError("route must be omitted or 'research'")
    resolved = None
    from ..webcortex import projects
    if previous is None:        # D-V1: the subject this surface last talked about, kept in the individual
        last = projects.surface(c.db, "console")["task_id"]
        row = c.db.execute("SELECT objective FROM web_tasks WHERE id=?", (last,)).fetchone() if last else None
        previous = row[0] if row else None
    research_only = b.get("route") == "research"     # SEC-01: a look-up is never an action
    if not research_only and mode in (None, "auto") and isinstance(objective, str) and len(objective) <= 2000:
        from . import deadlines
        proposal = deadlines.preview(c.db, objective)
        if proposal:
            return proposal
    routed = {}                 # Day 1 package 6: why conversation sent it on, kept with the task
    if isinstance(objective, str) and objective.strip() and not intent.resume_intent(projects.parse(objective)["rest"]):
        talked = _talked(c, b, objective, previous, routed)
        if talked is not None and talked["kind"] == "talk":
            return talked
        if talked is not None:          # "yes" to the look-up the last reply offered (SEC-02): its exact question first,
            if not approvals.skipped(c.db, LOOK_UP):    # editable, unless the owner chose to skip that step for good
                return {"kind": "look_up", "question": talked["objective"], "left_out": talked["left_out"]}
            objective, research_only = talked["objective"], True
        topic = None if talked else intent.history_topic(objective)
        if topic and mode in (None, "auto") and b.get("route") is None:
            return {"kind": "history", "objective": " ".join(objective.split()), "topic": topic,
                    "history": evolution.changes(c.db, topic, c.now),
                    "research": {"objective": " ".join(objective.split()), "route": "research"}}
        follow = None if talked else intent.followup(objective, previous)
        if follow and "clarify" in follow:
            return {"kind": "clarify", "objective": " ".join(objective.split()), "clarify": follow["clarify"],
                    "anaphor": follow["anaphor"]}
        if follow:
            resolved, objective = follow, follow["question"]
    from ..dialogue import store as dstore, turn
    helped = turn.danger_reply(c.db, objective, c.now, person=dstore.OWNER, surface="console") \
        if isinstance(objective, str) else None
    if helped is not None:      # an explicit kind, a project prefix: words of danger get the help, as a reply (UAT-05)
        return helped
    try:
        task = orchestrator.submit(c.db, objective, c.now, mode=None if mode in (None, "auto") else mode,
                                   origin="console", authorization=b.get("authorization"), surface="console",
                                   resume=mode in (None, "auto"), look_up=research_only, routed=routed or None)
    except ValidationError as error:
        findings = orchestrator.screen(c.db, objective, wstate.get_config(c.db)) \
            if isinstance(objective, str) and b.get("authorization") is None else []
        if not findings:
            raise
        return {"kind": "refused", "refused": "private_data", "kinds": sorted({f["kind"] for f in findings}),
                "error": str(error)}
    if resolved and "id" in task:
        task = task | {"resolved_followup": {k: resolved[k] for k in ("question", "subject", "anaphor",
                                                                      "previous")}}
    return task | {"active_project": projects.surface(c.db, "console")["project"]}     # V1 K3: shown beside the line


def _talked(c, b, objective, previous, routed=None):
    """Conversation (dialogue/turn.py answer) for a message sent as the automatic choice: {"kind": "talk", ...}, or
    {"kind": "look_up", "objective"} (the person said yes to the look-up the last reply offered), or None: the research
    path as before. Never for a message with an explicit kind, `route` research or an authorization, one that already has
    a better answer (dialogue/door.py: a project prefix, a resume, its own history, a follow-up of
    `previous`), or an action the console may ask for (orchestrator.asks_for_action: a granted place it names)."""
    if b.get("mode") not in (None, "auto") or b.get("route") is not None or b.get("authorization") is not None:
        return None
    from ..dialogue import door
    if door.kept(c.db, objective, previous, c.now):
        return None
    from ..webcortex import orchestrator
    if orchestrator.asks_for_action(c.db, objective, c.now, origin="console"):
        return None
    from ..dialogue import turn
    key = b.get("saying")
    if key is None:
        return turn.answer(c.db, objective, c.now, surface="console", routed=routed)
    try:            # Day 1 package 6 (item 5): the reply's checked sentences, read by GET /api/talk/saying meanwhile
        return turn.answer(c.db, objective, c.now, surface="console", routed=routed,
                           on_said=lambda text: _said_so_far(key, text))
    finally:
        with _SAYING_LOCK:
            _SAYING.pop(key, None)


# Day 1 package 6 (item 5): a reply being written, by the id its page gave with the message (POST /api/web/tasks
# `saying`): only what turn.answer has already checked, and only until the reply is returned. At most MAX_SAYING.
_SAYING, _SAYING_LOCK, MAX_SAYING = {}, threading.Lock(), 32
_SAYING_ID = re.compile(r"[A-Za-z0-9_-]{8,64}")


def _said_so_far(key, text):
    with _SAYING_LOCK:
        if key in _SAYING or len(_SAYING) < MAX_SAYING:
            _SAYING[key] = text


def _talk_saying(c, p, q, b):
    """The checked part of a reply still being written (?id=, as sent with the message): {"said": text, "" if none}."""
    key = _query(q, ("id",)).get("id")
    if not isinstance(key, str) or not _SAYING_ID.fullmatch(key):
        raise ValidationError("id must be 8 to 64 letters, digits, '-' or '_'")
    with _SAYING_LOCK:
        return {"said": _SAYING.get(key, "")}


def _talk(c, p, q, b):
    """How we talk (dialogue/cli.py view): the owner's conversation switches, what was learned and the choices."""
    from ..dialogue import cli as talk, store as dstore
    _query(q, ())
    return talk.view(c.db, dstore.OWNER, c.now)


def _talk_set(c, p, q, b):
    """One change to how we talk (dialogue/cli.py change): a switch, a choice, "Not right", Start over or a forget."""
    from ..dialogue import cli as talk, store as dstore
    return talk.change(c.db, dstore.OWNER, b, c.now)


def _web_resume_offer(c, p, q, b):
    """The one continuation the console's line offers on load or return (V1 P-b): the resume resolver's answer for
    this console's active project (webcortex/resume.py answer: a state card, one "which_task" question, or no earlier
    work), read without writing; ?task=<id> is one candidate of that question, chosen by the owner (404 otherwise)."""
    from ..instance.errors import NotFound
    from ..webcortex import projects, resume
    q = _query(q, ("task",))
    project = projects.surface(c.db, "console")["project"]
    task = _task_id(q["task"]) if q.get("task") else None
    out = resume.answer(c.db, "resume", c.now, project=project, surface="console", task_id=task)
    if out is None:
        raise NotFound("that task is not one of your tasks to pick up")
    return out | {"active_project": project}


def _web_task(c, p, q, b):
    from ..webcortex import caution, orchestrator, whatif
    out = orchestrator.get(c.db, _task_id(p[0]))
    if isinstance(out.get("result"), dict) and out["status"] in TERMINAL_STATES:
        # ADR-065 (Wave 4 lane D): the owner's caution where the answer rests on sources that cannot be shown
        # independent; computed for this view, display only
        out["caution"] = caution.for_report(c.db, out["id"], out["result"])
    calculation = whatif.kept(c.db, out["id"], c.now)     # V1 P-d: the calculation the owner kept, for the form
    if calculation is not None:
        out["calculation"] = calculation
    return out


def _web_discard(c, p, q, b):
    """Discard a research that stopped before it finished (V1 P-d, the interrupt line's Discard): the owner's forget
    of that task with what it kept (governance.forget_research, as `nsf forget research`; checkpoint archives
    rewritten without it). Nothing is queued or restarted. Only a cancelled or failed research: cancel a running one
    first; a finished one, a report finished with gaps (`partial`: forget it as research) or an action is refused
    (409)."""
    from ..instance.errors import Conflict
    from ..webcortex import orchestrator
    _fields(b)
    task = orchestrator.get(c.db, _task_id(p[0]))
    if task["status"] not in ("cancelled", "failed") or task["mode"] == "act":
        state = {"partial": "a report finished with gaps", "completed": "finished"}.get(task["status"],
                                                                                        "not stopped")
        raise Conflict(f"only a research that stopped before it finished can be discarded; this one is {state}")
    from ..instance import forgetting
    return forgetting.forget(c.db, "research", task["id"], c.now)


def _web_forget(c, p, q, b):
    """Forget one research from the page, finished or stopped, with what it kept and every archive that held it
    (SEC-04; instance/forgetting.py, as `nsf forget research`). A research still running is refused (409): cancel it
    first."""
    from ..instance import forgetting
    from ..instance.errors import Conflict
    from ..webcortex import orchestrator
    from ..webcortex.types import TERMINAL_STATES
    _fields(b)
    task = orchestrator.get(c.db, _task_id(p[0]))
    if task["status"] not in TERMINAL_STATES:
        raise Conflict("this research is still running: cancel it first, then forget it")
    return forgetting.forget(c.db, "research", task["id"], c.now)


def _web_project_forget(c, p, q, b):
    """Forget a project's name from the page (SEC-04; as `nsf forget project NAME`): no surface has it active any
    more and nothing is tagged with it; what was tagged stays, without the name."""
    from ..instance import forgetting
    _fields(b, ("name",))
    if not isinstance(b["name"], str):
        raise ValidationError("name the project to forget")
    return forgetting.forget(c.db, "project", b["name"], c.now)


def _web_whatif(c, p, q, b):
    """The task's kept calculation asked again with the values the owner edited in the form (V1 K11, P-d;
    webcortex/whatif.py reask): computed on a copy, nothing written; {"keep": true} stores it as one more imagined
    record (a simulation, never evidence)."""
    from ..webcortex import whatif
    _fields(b, ("assumptions",), ("keep",))
    if not isinstance(b.get("keep", False), bool):
        raise ValidationError("keep must be true or false")
    return whatif.reask(c.db, _task_id(p[0]), b["assumptions"], c.now, keep=b.get("keep", False))


def _web_evidence(c, p, q, b):
    from ..webcortex import orchestrator
    return orchestrator.evidence(c.db, _task_id(p[0]))


def _web_cancel(c, p, q, b):
    from ..webcortex import orchestrator
    _fields(b)
    return orchestrator.cancel(c.db, _task_id(p[0]), c.now)


def _web_resume(c, p, q, b):
    """Queue the task again for the worker (orchestrator.requeue): a failed task keeps its id and resumes from its
    checkpoint; a partial or cancelled task continues as a new task linked by parent_id."""
    from ..webcortex import orchestrator
    _fields(b)
    return orchestrator.requeue(c.db, _task_id(p[0]), c.now, origin="console", decides_action=True)


def _web_knowledge(c, p, q, b):
    from ..webcortex import knowledge
    q = _query(q, ("topic", "limit"))
    limit = _number(q.get("limit", "30"), "limit", int)
    if not 1 <= limit <= 100:
        raise ValidationError("limit must be between 1 and 100")
    topic = (q.get("topic") or "").strip()
    if topic:
        out = knowledge.query(c.db, topic, c.now, limit=limit)
    else:
        cfg = wstate.get_config(c.db)
        recent = knowledge.rows(c.db, "id IN (SELECT id FROM web_knowledge ORDER BY updated_at DESC, id DESC "
                                "LIMIT ?)", (limit,))
        items = [knowledge.describe(c.db, item, c.now, cfg) for item in reversed(recent)]
        out = {"topic": None, "as_of": c.now, "items": items, "matched": len(items)}
    for item in out["items"]:
        item["feedback"] = knowledge.feedback(c.db, item["key"], limit=5)
    from ..webcortex import caution         # ADR-065: display only, computed for this view
    for item, shown in zip(out["items"], caution.for_knowledge(c.db, out["items"])):
        item["caution"] = shown
    return out


def _web_review(c, p, q, b):
    from ..webcortex import knowledge
    _fields(b, ("accept",), ("note",))
    return knowledge.review(c.db, int(p[0]), b["accept"], c.now, note=_note(b))


def _web_knowledge_action(action):
    def handler(c, p, q, b):
        from ..webcortex import knowledge
        if action in ("archive", "reject"):
            _fields(b, (), ("note",))
            return getattr(knowledge, action)(c.db, int(p[0]), c.now, note=_note(b))
        _fields(b)
        if action == "refresh":   # the owner's refresh, not autonomous research
            return knowledge.refresh(c.db, int(p[0]), c.now, origin="console")
        if action == "forget":    # the one forget: the archives at once, and the words on what remains (WEB-20)
            from ..instance import forgetting
            return forgetting.forget(c.db, "knowledge", int(p[0]), c.now)
        return getattr(knowledge, action)(c.db, int(p[0]), c.now)
    return handler


def _web_monitors(c, p, q, b):
    """Monitors, each with its most recent findings (meaningful changes, newest first)."""
    from ..webcortex import scheduler
    return [m | {"findings": scheduler.findings(c.db, m["id"], limit=5)} for m in scheduler.monitor_list(c.db)]


def _web_monitor_add(c, p, q, b):
    from ..webcortex import scheduler
    wstate.require_enabled(c.db)   # API_CONTRACTS §8: 409 while web access is disabled
    _fields(b, ("topic", "interval_hours"), ("mode",))
    hours = b["interval_hours"]
    if isinstance(hours, bool) or not isinstance(hours, (int, float)) or not 1 <= hours <= 24 * 366:
        raise ValidationError("interval_hours must be a number between 1 and 8784")
    return scheduler.monitor_add(c.db, b["topic"], c.now, interval=float(hours) * 3600,
                                 mode=b.get("mode") or "continuous", authorized_by="owner")


def _web_monitor_action(action):
    def handler(c, p, q, b):
        from ..webcortex import scheduler
        wstate.require_enabled(c.db)
        _fields(b)
        return getattr(scheduler, f"monitor_{action}")(c.db, int(p[0]), c.now)
    return handler


def _llm_status(c, p, q, b):
    """Inference gateway health (an explicit state, never a guess), reasoning settings and the last 24 h of token
    accounting. Contacts only the owner-configured endpoint (loopback, or off-host with remote_allowed);
    ?probe=1 also generates a one-word reply."""
    from ..inference import config as iconfig
    from ..inference.gateway import Gateway
    from ..inference.ledger import Ledger, ledger_path
    q = _query(q, ("probe",))
    gw = Gateway.from_db(c.db, c.path)
    path = ledger_path(c.path)
    return {"health": gw.health(probe=q.get("probe") in ("1", "true")), "config": iconfig.public(gw.cfg),
            "usage_24h": Ledger(path).summary(since=c.now - 86400) if path.exists() else None}


def _resources(c, p, q, b):
    """Memory/GPU/container use, the pressure level and what the scheduling policies decide now (RD-46;
    resources.status). ?cold_start=1 also reads each neuroscifi-* container's last start-to-ready time."""
    from .. import resources
    q = _query(q, ("cold_start", "quick"))
    if q.get("quick") in ("1", "true"):     # the overview's Resources card (ADR-053): memory and policies only, no
        return resources.status(c.path, full=False)    # subprocess (as `nsf resources --quick`)
    return resources.status(c.path, full=True, cold_start=q.get("cold_start") in ("1", "true"))


def _presence(c, p, q, b):
    """Presence state long-poll (presence/routes.py): ?since=<version>&wait=<seconds, at most 20>."""
    from ..presence import routes
    return routes.console_state(c, q)


def _presence_scene(c, p, q, b):
    """A Tier C doodle proposal from the local model, validated; or the nearest canonical as fallback."""
    from ..presence import routes
    return routes.console_scene(c, b)


def _presence_expression(c, p, q, b):
    """How the entity may express one task: the question's meaning, or the local model's own composition."""
    from ..presence import routes
    return routes.console_expression(c, b)


def _presence_meaning(c, p, q, b):
    """What the clauses of the conversation on the screen are about, for the entity's shape (presence/meaning.py)."""
    from ..presence import routes
    return routes.console_meaning(c, b)


# ---- Sleep (docs/sleep; spec section 11): the record the Growth view's Sleep card shows, and the owner's commands -----
# A refusal is 409 with its fixed word as the error (a refused owner action, as POST /api/web/monitors while web
# access is off); a setting that is refused is 400 with config's fixed word. Neither route runs a pass of the cycle:
# the request is recorded (and applied at once when no pass holds the cycle), and the scheduler does the work.
SLEEP_BY = "owner:console"
SLEEP_SETTINGS = ("enabled", "schedule", "timezone", "intensity", "duration_minutes", "money_cap")
SLEEP_SCHEDULER_SECONDS = 60.0   # how long the answer "does something run sleep's pass" is kept (two systemctl calls)


def _sleep_record(c):
    """The sleep record (sleep/view.py), with the scheduler's answer kept for SLEEP_SCHEDULER_SECONDS per console: the
    card polls every 15 s and every command replies with the record, and the check may take seconds on a slow
    systemd. view.scheduler never raises (an exception there reads as None: sleep cannot tell)."""
    from ..sleep import view
    kept = getattr(c.server, "sleep_scheduler", None)
    t = time.monotonic()
    if kept is None or t - kept[0] >= SLEEP_SCHEDULER_SECONDS:
        kept = (t, view.scheduler())
        if c.server is not None:
            c.server.sleep_scheduler = kept
    return view.record(c.db, c.now, running=lambda: kept[1])


def _sleep(c, p, q, b):
    _query(q, ())
    return _sleep_record(c)


def _sleep_now(c, p, q, b):
    from ..instance.errors import Conflict
    from ..sleep import cycle
    _fields(b)
    opened = cycle.start_now(c.db, c.now, by=SLEEP_BY)
    if opened["action"] != "opened":
        raise Conflict(opened["reason"])
    return {"result": opened, "sleep": _sleep_record(c)}


def _sleep_request(word):
    def handler(c, p, q, b):
        from ..instance.errors import Conflict
        from ..sleep import cycle
        _fields(b)
        out = cycle.request(c.db, c.now, word, by=SLEEP_BY)
        if out["cycle"] is None or out["reason"] == "cancel_pending":
            raise Conflict(out["reason"])
        return {"result": out, "sleep": _sleep_record(c)}
    return handler


def _sleep_config(c, p, q, b):
    """Any of SLEEP_SETTINGS, merged onto the saved settings (the defaults when the saved row is damaged), checked as
    `nsf sleep config` checks them: a value config refuses is refused with its word, and so is a zone your machine
    does not know (window.WARNINGS: never read as UTC). Turning sleep off with a cycle open cancels it (save_settings)."""
    from ..sleep import config, cycle, window
    _fields(b, (), SLEEP_SETTINGS)
    if not b:
        raise ValidationError("no_change")
    cfg = config.load(c.db).config
    fields = {"enabled": cfg.enabled, "schedule": cfg.schedule, "timezone": cfg.timezone, "intensity": cfg.intensity,
              "duration_minutes": cfg.duration_minutes, "money_cap": cfg.money_cap}
    changes = dict(b)
    if "schedule" in changes:
        changes["schedule"] = config.schedule_from_json(changes["schedule"])
    new = config.SleepConfig(**(fields | changes))
    if "timezone" in b and new.timezone != window.SYSTEM:
        _, warning = window.zone(new.timezone)
        if warning is not None:
            raise ValidationError(warning)
    out = cycle.save_settings(c.db, new, c.now, by=SLEEP_BY)
    return {"result": {"cancel": out["cancel"]}, "sleep": _sleep_record(c)}


# ---- Rest (continual-learning spec section 12): the Growth view's Rest card, and the owner's switch, undo and timing ------
# The owner's session only (token, Host, Origin, as every route here; Pocket has none of them). The card's data is
# rest/view.py card; each change goes through the function `nsf rest` or `nsf growth` itself calls.
REST_BY = "owner:console"


def _rest_card(c):
    from ..rest import run, view
    return view.card(c.db, c.now, run.moment(lambda: c.now))


def _rest(c, p, q, b):
    _query(q, ())
    return _rest_card(c)


def _rest_config(c, p, q, b):
    from ..rest import cli
    on = _fields(b, ("enabled",))["enabled"]
    if not isinstance(on, bool):
        raise ValidationError("enabled must be true or false")
    _, said = cli.switch(c.db, on, c.now, by=REST_BY)
    return {"said": said, "rest": _rest_card(c)}


def _rest_timing(c, p, q, b):
    from ..rest import cli
    _fields(b, ("action",), ("person",))
    action, person = b["action"], b.get("person")
    if action in ("on", "off") and person is None:
        _, said = cli.timing_switch(c.db, action == "on", c.now, by=REST_BY)
    elif action == "forget" and person in ("owner", "all"):
        _, said = cli.forget(c.db, person, c.now)
    else:
        raise ValidationError("action is on or off, or forget with a person of owner or all")
    return {"said": said, "rest": _rest_card(c)}


def _rest_undo(c, p, q, b):
    from ..growth import cli
    ident = _fields(b, ("id",))["id"]
    if not isinstance(ident, str):
        raise ValidationError("id must be a string")
    try:
        _, said = cli.undo(c.db, ident, c.now)
    except NotFound:                  # (the terminal's words name a command)
        raise NotFound("there is nothing with that id any more") from None
    except cli.Refused as error:
        raise Conflict(str(error)) from None
    return {"said": said, "rest": _rest_card(c)}


def _phones_invite(c, p, q, b):
    """Add a device (ADR-043): a new one-use invitation from the running Pocket bridge, with its two QR codes.
    {"renew": true}: the view's automatic renewal, which does not reopen the setup page's certificate window."""
    _fields(b, (), ("renew",))
    if not isinstance(b.get("renew", False), bool):
        raise ValidationError("renew must be true or false")
    from . import phones
    return phones.invite(c.server, renew=b.get("renew", False))


def _phones_status(c, p, q, b):
    """Whether the invitation ?id= was used yet: used, pending, expired, unknown, or stopped (no bridge)."""
    from . import phones
    return phones.status(c.server, (q.get("id") or [""])[0])


def _phones_devices(c, p, q, b):
    """Every paired device (Day 1 package 7, O-3): its name, when it was paired and whether it is your own."""
    from . import phones
    return phones.devices(c.server)


def _phones_unpair(c, p, q, b):
    """Unpair the device {"label"} at once; a family's last device takes what that family said with it."""
    _fields(b, ("label",), ())
    if not isinstance(b["label"], str) or not b["label"].strip() or len(b["label"]) > 200:
        raise ValidationError("label must name a paired device")
    from . import phones
    return phones.unpair(c.server, b["label"])


def _phones_own(c, p, q, b):
    """"Is this your own phone?" answered for the phone that used invitation {"id"}: {"own": true} or false."""
    _fields(b, ("id", "own"), ())
    if not isinstance(b["id"], str) or not isinstance(b["own"], bool):
        raise ValidationError("id must be an invitation id and own true or false")
    from . import phones
    return phones.own(c.server, b["id"], b["own"])


def _places(c, p, q, b):
    """The Allowed places page (Day 1 package 5): the folders allowed now, and the usual folders to start choosing
    from. Through setup_cli's owner functions: this module names nothing of the action system."""
    from .. import setup_cli
    _query(q, ())
    return {"allowed": setup_cli.places_allowed(c.db, c.now), "usual": setup_cli.place_folders(db=c.db)["folders"],
            "reach": list(setup_cli.PLACE_REACH), "until": list(setup_cli.PLACE_UNTIL)}


def _places_folders(c, p, q, b):
    """The folders inside one folder of the home folder, `?rel=` as the page was given it (never typed)."""
    from .. import setup_cli
    return setup_cli.place_folders(_query(q, ("rel",)).get("rel"), db=c.db)


def _places_allow(c, p, q, b):
    """Allow a folder the person chose and confirmed on the page: {"rel", "reach", "until"}. Every rule is checked
    again by setup_cli, whatever was sent."""
    from .. import setup_cli
    _fields(b, ("rel", "reach", "until"), ())
    return {"allowed": setup_cli.place_allow(c.db, b["rel"], b["reach"], b["until"], c.now)}


def _places_run(c, p, q, b):
    """Decision O-9: a folder allowed to change files before also runs a script there when asked: {"id"}."""
    from .. import setup_cli
    _fields(b, ("id",), ())
    if not isinstance(b["id"], str) or len(b["id"]) > 64:
        raise ValidationError("id must be an allowed folder's id")
    return {"allowed": setup_cli.place_run(c.db, b["id"], c.now)}


def _places_remove(c, p, q, b):
    """Remove an allowed folder at once: {"id"}."""
    from .. import setup_cli
    _fields(b, ("id",), ())
    if not isinstance(b["id"], str) or len(b["id"]) > 64:
        raise ValidationError("id must be an allowed folder's id")
    setup_cli.place_remove(c.db, b["id"], c.now)
    return {"removed": b["id"]}


def _learned(c, p, q, b):
    """What it has learned (Day 1 package 8, instance/learning_gate.py listing): each learning with its id and an undo."""
    from ..instance import learning_gate
    _query(q, ())
    return learning_gate.listing(c.db, now=c.now)


def _learned_undo(c, p, q, b):
    """Undo one learning by its id, for good: {"id"}."""
    from ..instance import learning_gate
    _fields(b, ("id",), ())
    return learning_gate.undo(c.db, b["id"], c.now)


SEGMENT = r"([^/]+)"
ROUTES = [(method, re.compile(f"^/api/{pattern}$"), handler) for method, pattern, handler in (
    ("GET", "inventory", _inventory),
    ("GET", "self", _self),
    ("GET", "imagined", _imagined),
    ("GET", "epochs", _epochs),
    ("POST", "epochs", _start_epoch),
    ("GET", f"epochs/{SEGMENT}/beliefs", _explain),
    ("GET", f"epochs/{SEGMENT}/explain", _explain),
    ("GET", f"epochs/{SEGMENT}/match", _match),
    ("GET", f"epochs/{SEGMENT}/decision", _decision),
    ("POST", f"epochs/{SEGMENT}/decide", _decide),
    ("GET", f"epochs/{SEGMENT}/evidence", _evidence),
    ("POST", "observe", _observe),
    ("GET", "pending", _pending),
    ("POST", r"pending/(\d+)/resolve", _resolve),
    ("GET", "talk", _talk),
    ("GET", "talk/saying", _talk_saying),
    ("POST", "talk", _talk_set),
    ("GET", "approvals", _approvals),
    ("POST", "approvals", _approvals_set),
    ("POST", "forget", _forget),
    ("POST", "promote", _promote_evidence),
    ("GET", "graphs", _graphs),
    ("POST", "graphs/learn", _graph_learn),
    ("GET", r"graphs/(\d+)", _graph),
    ("POST", "graphs/coactivation", _coactivation),
    ("POST", r"graphs/(\d+)/evaluate", _graph_evaluate),
    ("POST", r"graphs/(\d+)/promote", _graph_promote),
    ("POST", r"graphs/(\d+)/reject", _graph_reject),
    ("GET", "datasets", _datasets),
    ("POST", "datasets/simulate", _simulate),
    ("POST", "recall", _recall),
    ("GET", "checkpoints", _checkpoints),
    ("POST", "checkpoints", _checkpoint_create),
    ("POST", "checkpoints/prune", _checkpoint_prune),
    ("POST", "checkpoints/rebuild", _checkpoint_rebuild),
    ("POST", r"checkpoints/(\d+)/verify", _checkpoint_verify),
    ("GET", r"checkpoints/(\d+)/download", _checkpoint_download),
    ("GET", "install", _install),
    ("GET", "trash", _trash),
    ("POST", "trash/restore", _trash_restore),
    ("POST", "trash/put-back", _trash_put_back),
    ("GET", "memory", _memory),
    ("GET", "llm/status", _llm_status),
    ("GET", "resources", _resources),
    ("POST", "phones/invite", _phones_invite),
    ("GET", "phones/invite", _phones_status),
    ("POST", "phones/own", _phones_own),
    ("GET", "places", _places),                     # Day 1 package 5: the Allowed places page
    ("GET", "places/folders", _places_folders),
    ("POST", "places", _places_allow),
    ("POST", "places/remove", _places_remove),
    ("GET", "learned", _learned),                   # Day 1 package 8: What it has learned
    ("POST", "learned/undo", _learned_undo),
    ("POST", "places/run", _places_run),            # decision O-9
    ("GET", "phones/devices", _phones_devices),
    ("POST", "phones/unpair", _phones_unpair),
    ("GET", "presence", _presence),
    ("POST", "presence/scene", _presence_scene),
    ("POST", "presence/expression", _presence_expression),
    ("POST", "presence/meaning", _presence_meaning),
    ("GET", "sleep", _sleep),
    ("POST", "sleep/now", _sleep_now),
    *(("POST", f"sleep/{word}", _sleep_request(word)) for word in ("wake", "pause", "resume", "cancel")),
    ("POST", "sleep/config", _sleep_config),
    ("GET", "rest", _rest),
    ("POST", "rest/config", _rest_config),
    ("POST", "rest/timing", _rest_timing),
    ("POST", "rest/undo", _rest_undo),
    ("GET", "web/status", _web_status),
    ("POST", "web/config", _web_config_set),
    ("GET", "web/autonomy", _web_autonomy),
    ("POST", "web/autonomy", _web_autonomy_set),
    ("GET", "web/nodes", _web_nodes),
    ("POST", "web/nodes", _web_nodes_set),
    ("GET", "web/tasks", _web_tasks),
    ("POST", "web/tasks", _web_submit),
    ("POST", "web/deadline", _deadline),
    ("POST", "web/deadline/preview", _deadline_preview),
    ("GET", "web/resume", _web_resume_offer),
    ("GET", f"web/tasks/{SEGMENT}", _web_task),
    ("GET", f"web/tasks/{SEGMENT}/evidence", _web_evidence),
    ("POST", f"web/tasks/{SEGMENT}/cancel", _web_cancel),
    ("POST", f"web/tasks/{SEGMENT}/resume", _web_resume),
    ("POST", f"web/tasks/{SEGMENT}/whatif", _web_whatif),
    ("POST", f"web/tasks/{SEGMENT}/discard", _web_discard),
    ("POST", f"web/tasks/{SEGMENT}/forget", _web_forget),
    ("POST", "web/projects/forget", _web_project_forget),
    ("GET", "web/knowledge", _web_knowledge),
    ("POST", r"web/knowledge/(\d+)/review", _web_review),
    *(("POST", rf"web/knowledge/(\d+)/{name}", _web_knowledge_action(name))
      for name in ("archive", "reject", "refresh", "forget")),
    ("GET", "web/monitors", _web_monitors),
    ("POST", "web/monitors", _web_monitor_add),
    *(("POST", rf"web/monitors/(\d+)/{name}", _web_monitor_action(name)) for name in ("pause", "resume", "stop")),
    # OMNIMIND lane U (ADR-079): what is kept and made (console/artifacts.py)
    ("GET", "artifacts", artifact_view.listing),
    ("POST", "artifacts/make", artifact_view.make),
    ("GET", r"artifacts/jobs/([0-9a-f]{32})", artifact_view.job_or_404),
    ("POST", "artifacts/uploads", artifact_view.upload_start),
    ("POST", r"artifacts/uploads/([0-9a-f]{32})/chunk", artifact_view.upload_chunk),
    ("POST", r"artifacts/uploads/([0-9a-f]{32})/finish", artifact_view.upload_finish),
    ("POST", r"artifacts/uploads/([0-9a-f]{32})/cancel", artifact_view.upload_cancel),
    ("GET", r"artifacts/(artifact-[0-9a-f]{32})", artifact_view.detail),
    ("GET", r"artifacts/(artifact-[0-9a-f]{32})/content", artifact_view.content),
    ("GET", r"artifacts/(artifact-[0-9a-f]{32})/preview", artifact_view.preview),
    ("POST", r"artifacts/(artifact-[0-9a-f]{32})/image", artifact_view.image),
    ("POST", r"artifacts/(artifact-[0-9a-f]{32})/feedback", artifact_view.feedback),
    ("POST", r"artifacts/(artifact-[0-9a-f]{32})/forget", artifact_view.forget),
)]
RAW_BODY = re.compile(r"^/api/artifacts/uploads/[0-9a-f]{32}/chunk$")   # the one route whose body is bytes


class _Context:
    def __init__(self, db, path, now, server=None):
        self.db, self.path, self.now, self.server = db, path, now, server


class Handler(BaseHTTPRequestHandler):
    timeout = 30

    def version_string(self):
        return "nsf-console"

    def log_message(self, *args):
        pass  # No URL, token, body or address in logs.

    def reply(self, code, body=b"", mime="application/json", extra=None):
        if not isinstance(body, bytes):
            body = json.dumps(body, allow_nan=False).encode()
        self.send_response(code)
        for name, value in {"Content-Type": mime, "Content-Length": str(len(body)), **HEADERS,
                            **(extra or {})}.items():
            self.send_header(name, value)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def reply_raw(self, code, body, mime):
        """Bytes (an artifact's), with the same headers as every reply, written in bounded pieces (ADR-079)."""
        self.send_response(code)
        for name, value in {"Content-Type": mime, "Content-Length": str(len(body)), **HEADERS}.items():
            self.send_header(name, value)
        self.end_headers()
        if self.command != "HEAD":
            view = memoryview(body)
            for start in range(0, len(body), artifact_view.CONTENT_CHUNK):
                self.wfile.write(view[start:start + artifact_view.CONTENT_CHUNK])

    def fail(self, code, message):
        self.reply(code, {"error": message})

    def send_error(self, code, message=None, explain=None):
        """http.server's own errors (bad request line, 414, 431, 501, ...) as JSON with the security headers;
        the default HTML page would echo request text and miss the CSP."""
        self.close_connection = True
        short = self.responses.get(code, ("error",))[0]
        body = json.dumps({"error": short.lower()}).encode()
        self.send_response(code)
        for name, value in {"Content-Type": "application/json", "Content-Length": str(len(body)), **HEADERS,
                            "Connection": "close"}.items():
            self.send_header(name, value)
        self.end_headers()
        if self.command != "HEAD" and code >= 200 and code not in (204, 304):
            self.wfile.write(body)

    def _trusted_origin(self):
        """Host must name this loopback server; a present Origin must be exactly http://<Host>."""
        port = self.server.server_port
        host = self.headers.get("Host", "")
        if host not in (f"127.0.0.1:{port}", f"localhost:{port}", f"{CONSOLE_HOST}:{port}"):
            return False
        origin = self.headers.get("Origin")
        return origin is None or origin == "http://" + host

    def _authorized(self):
        auth = self.headers.get("Authorization", "")
        if not auth.startswith("Bearer "):
            return False
        return hmac.compare_digest(auth[7:].encode(), self.server.token.encode())

    def handle_method(self):
        if not self._trusted_origin():
            return self.fail(403, "forbidden host or origin")
        url = urlsplit(self.path)
        if not url.path.startswith("/api/"):
            if artifact_view.serve_image(self, url.path):   # a minted, short-lived picture address (ADR-079)
                return
            asset = ASSETS.get(url.path)
            if self.command not in ("GET", "HEAD"):
                return self.fail(405 if asset or url.path == "/icon.svg" else 404, "method not allowed")
            if url.path == "/icon.svg":
                return self.reply(200, ICON, "image/svg+xml")
            if not asset:
                return self.fail(404, "not found")
            try:
                body = (WEB / asset[0]).read_bytes()
            except OSError:   # a listed asset missing on disk (incomplete install) is a 404, not a dropped connection
                return self.fail(404, "not found")
            return self.reply(200, body, asset[1])
        if not self._authorized():
            return self.fail(403, "missing or invalid session token; open the URL printed by `nsf console`")
        if url.path.startswith("/api/voice/"):   # own body rules: JSON <= 4 KiB, or one audio chunk <= 64 KiB
            from ..voice import http as voice_http
            return voice_http.console(self, url)
        matches = [(method, m, handler) for method, pattern, handler in ROUTES if (m := pattern.match(url.path))]
        if not matches:
            return self.fail(404, "unknown route")
        chosen = next(((m, h) for method, m, h in matches if method == self.command), None)
        if chosen is None:
            allow = ", ".join(sorted({method for method, _, _ in matches}))
            return self.reply(405, {"error": "method not allowed"}, extra={"Allow": allow})
        match, handler = chosen
        if r"(\d+)" in match.re.pattern and any(int(g) > MAX_ID for g in match.groups()):
            return self.fail(404, "unknown route")
        body = self._body()
        if body is None:
            return
        params = [unquote(g) for g in match.groups()]
        self._dispatch(handler, params, parse_qs(url.query, keep_blank_values=False), body)

    def _body(self):
        try:
            size = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            self.fail(400, "invalid Content-Length")
            return None
        if size < 0:
            self.fail(400, "invalid Content-Length")
            return None
        if self.command == "GET":
            if size or self.headers.get("Transfer-Encoding"):
                self.fail(400, "GET requests carry no body")
                return None
            return {}
        if self.headers.get("Transfer-Encoding"):
            self.fail(400, "chunked bodies are not accepted")
            return None
        if RAW_BODY.match(urlsplit(self.path).path):     # an upload chunk (ADR-079): bytes, at most one chunk
            if size > artifact_view.UPLOAD_CHUNK:
                self.close_connection = True
                self.fail(413, f"a chunk exceeds {artifact_view.UPLOAD_CHUNK} bytes")
                return None
            if self.headers.get_content_type() != "application/octet-stream":
                self.fail(400, "Content-Type must be application/octet-stream")
                return None
            return self.rfile.read(size) if size else b""
        limit = MAX_TEXT_BODY if urlsplit(self.path).path in TEXT_ROUTES else MAX_BODY
        if size > limit:
            self.close_connection = True
            self.fail(413, f"body exceeds {limit} bytes")
            return None
        if self.headers.get_content_type() != "application/json":
            self.fail(400, "Content-Type must be application/json")
            return None
        try:
            body = json.loads(self.rfile.read(size)) if size else None
        except (ValueError, UnicodeDecodeError):
            body = None
        if not isinstance(body, dict):
            self.fail(400, "body must be a JSON object")
            return None
        return body

    def _dispatch(self, handler, params, query, body):
        db = None
        try:
            db = store.open_existing(self.server.db_path)
            now = self.server.clock()
            if self.command == "GET":
                self._sweep_if_due(db, now)
            else:
                db.execute(f"PRAGMA busy_timeout={self.server.post_busy_ms}")
                governance.sweep(db, now, wait=governance.SHORT_WAIT)   # a request waits briefly on the files beside
                observe.console_post(db, urlsplit(self.path).path, body)          # O1: the person at the desk
            result = handler(_Context(db, self.server.db_path, now, self.server), params, query, body)
            if isinstance(result, artifact_view.Raw):
                self.reply_raw(200, result.body, result.mime)
            else:
                self.reply(200, result)
        except InstanceError as error:
            self.fail(error.http_status, str(error))
        except sqlite3.OperationalError as error:
            if "locked" in str(error) or "busy" in str(error):
                self.reply(503, {"error": "instance busy; retry"}, extra={"Retry-After": "1"})
            else:
                self.fail(500, "internal error")
        except Exception:
            self.fail(500, "internal error")
        finally:
            if db is not None:
                db.close()

    def _sweep_if_due(self, db, now):
        """GETs stay readable behind a writer: sweep at most once a minute and give up quickly if the lock is busy."""
        server = self.server
        with server.sweep_lock:
            due = time.monotonic() - server.last_sweep >= SWEEP_EVERY
            if due:
                server.last_sweep = time.monotonic()
        if not due:
            return
        db.execute(f"PRAGMA busy_timeout={GET_SWEEP_BUSY_MS}")
        try:
            governance.sweep(db, now, wait=governance.SHORT_WAIT)
        except sqlite3.OperationalError as error:
            if "locked" not in str(error) and "busy" not in str(error):
                raise
        db.execute(f"PRAGMA busy_timeout={self.server.post_busy_ms}")

    def do_GET(self):
        self.handle_method()

    def do_HEAD(self):
        self.handle_method()

    def do_POST(self):
        self.handle_method()

    do_PUT = do_DELETE = do_PATCH = do_POST


from ..localserver import NoLookupBind  # noqa: E402  (below the line-pinned limits above; see tests/console inventory)


class ConsoleServer(NoLookupBind, ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, db_path, port=DEFAULT_PORT, *, token=None, clock=time.time, web_worker=False,
                 worker_options=None, pocket_db=None):
        """web_worker (opt-in, `nsf console --web-worker`): run queued research tasks in a background thread
        (scheduler.work with its own connection; it idles while web access is disabled). Off by default: the
        console service is confined to loopback, so research runs in the neuroscifi-webcortex service (`nsf web
        work`), which has network access; turn it on only for a development console that can reach the internet.
        Task leases keep two workers from running one task. worker_options: extra scheduler.work arguments, e.g.
        {"fixture": FixtureWeb, "providers": [...]} for offline tests."""
        self.db_path = Path(db_path).resolve()
        self.pocket_db = Path(pocket_db).expanduser().resolve() if pocket_db else None   # "Add a device" (phones.py)
        db = store.open_existing(self.db_path)  # refuse to start without an instance
        try:
            checkpoints.sweep(db, self.db_path)   # working copies a killed checkpoint/restore left (T5-03)
            from ..instance import forgetting
            forgetting.settle(db, clock())        # the archives of a forget killed before it rewrote them (OPS-10)
            from ..instance import learning_gate
            learning_gate.ensure(db, clock())     # Day 1 package 8: the one-time step for an individual made before
            from ..voice import transcripts
            transcripts.end_orphans(db, "console:", clock())   # voice sessions of a console that died (T5-08)
        finally:
            db.close()
        self.token = token or secrets.token_urlsafe(32)
        self.clock = clock
        self.post_busy_ms = POST_BUSY_MS
        self.sweep_lock, self.last_sweep = threading.Lock(), float("-inf")
        self.sleep_scheduler = None   # (when read, the answer): _sleep_record keeps it a minute
        self.worker_stop, self.worker = threading.Event(), None
        super().__init__((BIND, port), Handler)
        self.worker_options = {"clock": clock, **(worker_options or {})}
        from ..voice.beacon import SharedAudioBeacon   # the voice hub lives here: publish its audio state (RD-46)
        self.audio_beacon = SharedAudioBeacon(self.db_path).start()   # merged with the Pocket bridge's
        if web_worker:
            self.worker = threading.Thread(target=self._work, name="nsf-console-web-worker", daemon=True)
            self.worker.start()

    def _work(self):
        """The embedded worker loop: an unexpected error is logged (exception type and a truncated message, never
        a traceback or task content) and the loop restarts after an exponential back-off (5 s doubling to 60 s)."""
        from ..webcortex import scheduler
        delay = WORKER_RETRY
        while not self.worker_stop.is_set():
            started = time.monotonic()
            try:
                scheduler.work(self.db_path, stop=self.worker_stop, poll=WORKER_POLL, sleep=self.worker_stop.wait,
                               **self.worker_options)
            except Exception as exc:
                if time.monotonic() - started > WORKER_RETRY_MAX:
                    delay = WORKER_RETRY   # it ran fine for a while: start the back-off over
                message = " ".join(str(exc).split())[:200]
                print(f"nsf-console: research worker error: {type(exc).__name__}: {message}; retrying in "
                      f"{delay:g} s", file=sys.stderr, flush=True)
                self.worker_stop.wait(delay)
                delay = min(WORKER_RETRY_MAX, delay * 2)

    def server_close(self):
        beacon = getattr(self, "audio_beacon", None)   # OPS-11: a bind that failed leaves a server without it
        if beacon is not None:
            beacon.close()
        self.worker_stop.set()
        if self.worker is not None and self.worker is not threading.current_thread():
            self.worker.join(timeout=30)
        super().server_close()
        # Last (review F2): a request still being answered may write its transcript; the hub, once closed, makes
        # such a write in that request's own thread and starts no writer again.
        hub = getattr(self, "voice_hub", None)            # created on first use (voice.http.hub_for)
        if hub is not None:
            hub.close()                                   # its transcript writer and task followers end here

    def handle_error(self, request, client_address):
        # R6: a tab closed or reloaded while its presence long-poll waited raised BrokenPipeError at the reply,
        # five times in normal navigation; a client that went away is not an error worth reporting
        if isinstance(sys.exc_info()[1], (BrokenPipeError, ConnectionResetError, ConnectionAbortedError)):
            return
        print("nsf-console: connection error", file=sys.stderr, flush=True)  # no address, no traceback

    @property
    def url(self):
        return f"http://{CONSOLE_HOST}:{self.server_port}/#token={self.token}"


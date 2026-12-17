"""Service contracts: what NeuroSciFi's own clients need from each included service, as data (rows.json), and a
read-only probe that checks a running provider against it (`nsf services probe`, docs/platform/SERVICE_CONTRACTS.md).

The probe starts, wakes, stops and writes nothing. Per endpoint it asks the health path once (no key): refused is
"not running", 503 is "loading", any other answer is "running"; the rows of an endpoint that is not running are
`not_run`. A key is read with the product's own function and sent only after the product's own check that the
port belongs to the service (monitor.stranger), asked for the very IP address the probe connects to; an endpoint
given as a name (even "localhost") is sent nothing. One attempt per request; each row has a deadline that bounds
every read of every request it makes (a server dripping one byte at a time included), and the run has a budget. Every result is one of STATUSES; details are fixed sentences with bounded values, never a server's text,
a key, a path, a host name or a user name.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from importlib import resources
import json
import os
import platform
import time
from urllib.parse import urlsplit

from . import client

FORMAT = "nsf-services-probe/1"
ROWS_FORMAT = "nsf-service-rows/1"
STATUSES = ("pass", "fail", "not_run", "skipped", "cannot_check", "not_applicable")
ENDPOINTS = ("model", "embed", "rerank", "asr", "tts", "search")
SERVICES = ("search", "model", "memory", "voice")              # stack.services.NAMES (a test keeps them equal)
CHECK_MODULES = ("model", "memory", "voice", "search", "cross", "render")
ROW_IDS = tuple([f"L{i}" for i in range(1, 13)] + [f"M{i}" for i in range(1, 6)] + [f"V{i}" for i in range(1, 6)]
                + [f"Q{i}" for i in range(1, 5)] + [f"X{i}" for i in range(1, 7)])
ROW_KEYS = {"id", "service", "endpoints", "not_applicable", "title", "differs", "uses", "check", "severity", "internet",
            "key", "loaded", "offline", "needs", "source"}
OFF_COMPUTER = "this check runs only against a service on this computer"
STATE_WORDS = {"not running": "not running", "loading": "loading",
               "not answering": "the service did not answer its health check"}
SKIPPED = "it reaches the internet (--offline)"
BUDGET = "the time budget ran out"
STOPPED = "the service stopped answering"
CLOSING = {0: "Result: every required check passed.", 3: "Result: at least one required check failed.",
           4: "Result: nothing failed, but not everything could be checked.", 2: "Result: nothing to check."}
INDENT = " " * 11


@dataclass(frozen=True)
class Limits:
    connect: float = 2.0          # seconds to open a connection
    read: float = 30.0            # seconds for a row that needs no model answer
    generate: float = 60.0        # seconds for a row the model must answer
    budget: float = 300.0         # seconds for the whole run
    max_reply: int = 8 * 2 ** 20  # bytes of one reply; beyond it the row fails
    x3_window: float = 10.0       # X3: seconds the running gauge may take to come back
    l10_window: float = 5.0       # L10: seconds the next request may take after a client went away
    poll: float = 0.25            # seconds between two readings while waiting (X3)


def _refuse(reason):
    raise ValueError(f"the service rows are not valid: {reason}")


def _needs(row, endpoint) -> list:
    needs = row["needs"]
    return list(needs.get(endpoint, [])) if isinstance(needs, dict) else list(needs)


def load_rows() -> dict:
    """rows.json, checked against its rules (ValueError with a plain sentence when one is broken)."""
    try:
        data = json.loads(resources.files("neuroscifi.stack.contract").joinpath("rows.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        _refuse("rows.json cannot be read")
    if not isinstance(data, dict) or data.get("format") != ROWS_FORMAT or not isinstance(data.get("version"), int):
        _refuse("rows.json is not in the nsf-service-rows/1 format")
    points = data.get("endpoints")
    if not isinstance(points, dict) or set(points) != set(ENDPOINTS) or not all(
            isinstance(p, dict) and p.get("service") in SERVICES and str(p.get("health", "")).startswith("/")
            for p in points.values()):
        _refuse("the endpoints are not the six known ones")
    entries = data.get("entries")
    if not isinstance(entries, dict) or not set(entries) <= set(ENDPOINTS) or not all(
            isinstance(v, str) and v for v in entries.values()):
        _refuse("the entries do not name endpoints")
    rows, seen = data.get("rows"), []
    if not isinstance(rows, list):
        _refuse("there is no list of rows")
    for row in rows:
        if not isinstance(row, dict) or set(row) != ROW_KEYS:
            _refuse("a row has other fields than the known ones")
        rid = row["id"]
        if rid in seen:
            _refuse(f"{rid} is listed twice")
        if row["service"] not in SERVICES + ("all",):
            _refuse(f"{rid} names an unknown service")
        if not isinstance(row["endpoints"], list) or not row["endpoints"] \
                or not set(row["endpoints"]) <= set(ENDPOINTS):
            _refuse(f"{rid} names an unknown endpoint")
        if not isinstance(row["not_applicable"], dict) or not set(row["not_applicable"]) <= set(row["endpoints"]) \
                or not all(isinstance(v, str) and v for v in row["not_applicable"].values()):
            _refuse(f"{rid} has a not-applicable endpoint it does not list")
        if not isinstance(row["uses"], list) or not row["uses"] or not all(
                isinstance(u, dict) and set(u) == {"file", "symbol"} and str(u["file"]).startswith("src/neuroscifi/")
                and str(u["file"]).endswith(".py") and isinstance(u["symbol"], str) and u["symbol"]
                for u in row["uses"]):
            _refuse(f"{rid} does not name the client's use as file and symbol")
        module, _, check = str(row["check"]).partition(":")
        if module not in CHECK_MODULES or check != rid:
            _refuse(f"{rid} names no check of its own")
        if row["severity"] not in ("required", "optional") or row["offline"] not in ("run", "skip"):
            _refuse(f"{rid} has an unknown severity or offline rule")
        if not all(isinstance(row[k], bool) for k in ("internet", "key", "loaded")) \
                or (row["offline"] == "skip") != row["internet"]:
            _refuse(f"{rid} must be skipped offline exactly when it reaches the internet")
        needs = row["needs"]
        if isinstance(needs, dict) and not set(needs) <= set(row["endpoints"]):
            _refuse(f"{rid} needs a row on an endpoint it does not run on")
        if not isinstance(needs, (list, dict)):
            _refuse(f"{rid} has no list of needs")
        for endpoint in row["endpoints"]:
            for need in _needs(row, endpoint):
                before = next((r for r in rows[:len(seen)] if r["id"] == need), None)
                if before is None or endpoint not in before["endpoints"]:
                    _refuse(f"{rid} needs {need}, which does not run before it on {endpoint}")
        if not isinstance(row["title"], str) or not isinstance(row["source"], str) \
                or not isinstance(row["differs"], str):
            _refuse(f"{rid} has no title, source or difference from the client")
        seen.append(rid)
    if sorted(seen) != sorted(ROW_IDS):
        _refuse(f"the rows are not exactly the {len(ROW_IDS)} known ones")
    return data


def _split(url):
    parts = urlsplit(url)
    return parts.hostname or "", parts.port or 80


def _env_port(name, default) -> int:
    try:
        return int(os.environ.get(name) or default)
    except ValueError:
        return int(default)


def endpoints(names=ENDPOINTS) -> dict[str, tuple[str, int]]:
    """{endpoint: (host, port)}: where the deployment's launchers put each service on this computer, found the way
    the product's own service code finds it without opening the instance database:
      model          idle.service_port("vllm") (NSF_VLLM_PORT, else 8811);
      embed, rerank  idle.memory_settings() (deploy/memory/memory.env and the owner's override); an error there
                     gives the host "" (not used: its rows are cannot_check);
      asr, tts       NSF_VOICE_ASR_PORT / NSF_VOICE_TTS_PORT (what idle and deploy/voice/run.sh use), else the
                     port of voice/config.py's default asr_url / tts_url;
      search         the port of searxng.DEFAULT_URL.
    Not read: the individual's saved settings asr_url, tts_url and searxng_url, which live in the instance
    database: the probe never opens that database (no sqlite3 at all), so it changes nothing there. A service
    moved by those settings is reached with probe(endpoints=...)."""
    out = {}
    for name in names:
        if name == "model":
            from ...resources import idle
            out[name] = ("127.0.0.1", idle.service_port("vllm") or 8811)
        elif name in ("embed", "rerank"):
            from ...resources import idle
            memory = idle.memory_settings()
            out[name] = ("" if memory.get("error") else "127.0.0.1", memory[f"{name}_port"])
        elif name in ("asr", "tts"):
            from ...voice import config as vconfig
            _, port = _split(vconfig.DEFAULTS[f"{name}_url"])
            out[name] = ("127.0.0.1", _env_port(f"NSF_VOICE_{name.upper()}_PORT", port))
        elif name == "search":
            from ...webcortex.providers import searxng
            out[name] = ("127.0.0.1", _split(searxng.DEFAULT_URL)[1])
    return out


def _found(names) -> dict:
    """endpoints(), looked up when called (probe() takes an argument of the same name)."""
    return endpoints(names)


def _modules() -> dict:
    from . import cross, memory, model, render, search, voice
    found = {}
    for module in (model, memory, voice, search, cross, render):
        for rid, fn in module.CHECKS.items():
            found[f"{module.__name__.rsplit('.', 1)[1]}:{rid}"] = fn
    return found


def _wanted(rows, only) -> set | None:
    if only is None:
        return None
    by_id = {r["id"]: r for r in rows}
    out, todo = set(), [rid for rid in only if rid in by_id]
    while todo:
        rid = todo.pop()
        if rid not in out:
            out.add(rid)
            todo += [n for e in by_id[rid]["endpoints"] for n in _needs(by_id[rid], e)]
    return out


class _Run:
    """One probe run: the rows, the limits, the shared results and the time budget."""

    def __init__(self, data, *, offline, listeners, limits, reference, expected, wanted, config_dir, given,
                 random_weights=False):
        self.rows, self.offline, self.listeners, self.limits = data["rows"], offline, listeners, limits
        self.health_paths = {name: p["health"] for name, p in data["endpoints"].items()}
        self.reference, self.expected, self.wanted, self.config_dir = reference, expected, wanted, config_dir
        self.checks = _modules()
        self.results: dict = {}
        self.tokenize: list = []
        self.keys: dict = {}
        self.given = given
        self.random_weights = random_weights
        self.end = time.monotonic() + limits.budget

    def key(self, service):
        """(key, problem, key file whose owner may hold the port) for `service`: the key given to probe(), else the
        one the product reads."""
        if service not in self.keys:
            if service in self.given:
                self.keys[service] = client.given_key(service, self.given[service])
            else:
                reader = {"model": client.model_key, "memory": client.memory_key, "voice": client.voice_key}[service]
                self.keys[service] = (*reader(), client.key_file(service))
        return self.keys[service]

    def item(self, row, endpoint, result):
        self.results[(row["id"], endpoint)] = result
        return {"row": row["id"], "endpoint": endpoint, "status": result.status,
                "required": row["severity"] == "required", "detail": result.detail,
                "shape": result.shape if isinstance(result.shape, dict) else {"reply": result.shape},
                "ms": int(result.ms)}

    def state(self, http, endpoint):
        if time.monotonic() >= self.end:
            return "not checked", None
        try:
            health = http.get(self.health_paths[endpoint], deadline=min(self.end, time.monotonic() + self.limits.read))
        except client.Stopped:
            return "not running", None
        except (client.NoAnswer, client.TooLarge):
            return "not answering", None
        return ("loading" if health.status == 503 else "running"), health

    def endpoint(self, service, endpoint, host, port) -> tuple[str, list]:
        rows = [r for r in self.rows if endpoint in r["endpoints"] and (self.wanted is None or r["id"] in self.wanted)]
        out = []
        kind = client.where(host)
        if kind != "here":
            for row in rows:
                skip = row["not_applicable"].get(endpoint)
                out.append(self.item(row, endpoint, client.Result("not_applicable", skip) if skip else
                                     client.Result("cannot_check", client.NAMED if kind == "name" else OFF_COMPUTER)))
            return ("address is a name" if kind == "name" else "not on this computer"), out
        http = client.Http(host, port, self.limits)
        state, health = self.state(http, endpoint)
        ctx = client.Context(endpoint=endpoint, service=service, http=http, key=None, limits=self.limits,
                             results=self.results, expected=self.expected, listeners=self.listeners, port=port,
                             health=health, reference=self.reference, config_dir=self.config_dir,
                             tokenize=self.tokenize, random_weights=self.random_weights)
        owner = "unknown"
        for row in rows:
            skip = row["not_applicable"].get(endpoint)
            if skip:
                out.append(self.item(row, endpoint, client.Result("not_applicable", skip)))
                continue
            if state == "not checked" or time.monotonic() >= self.end:
                out.append(self.item(row, endpoint, client.Result("not_run", BUDGET)))
                continue
            if state != "running":
                out.append(self.item(row, endpoint, client.Result("not_run", STATE_WORDS[state])))
                continue
            if self.offline and row["offline"] == "skip":
                out.append(self.item(row, endpoint, client.Result("skipped", SKIPPED)))
                continue
            missing = next((n for n in _needs(row, endpoint) if not ctx.passed(n)), None)
            if missing:
                out.append(self.item(row, endpoint, client.Result("not_run", f"needs {missing}")))
                continue
            if row["key"]:
                key, problem, holder = self.key(service)
                if key and owner == "unknown":
                    owner = client.owner_refusal(host, port, holder, table=self.listeners)
                if key and owner:
                    out.append(self.item(row, endpoint, client.Result("cannot_check", client.OWNER_REFUSED)))
                    continue
                ctx.key, ctx.key_problem = key, problem
                if not key and row["id"] != "L9":
                    out.append(self.item(row, endpoint, client.Result("cannot_check", problem)))
                    continue
            out.append(self.item(row, endpoint, self.run(row, ctx)))
        return state, out

    def run(self, row, ctx) -> client.Result:
        allowance = self.limits.generate if row["loaded"] else self.limits.read
        if row["id"] == "X3":
            allowance += 2 * self.limits.x3_window      # one window to see the request counted, one to see it gone
        began = time.monotonic()
        ctx.deadline = min(self.end, began + allowance)
        try:
            result = self.checks[row["check"]](ctx)
        except client.Stopped:
            result = client.Result("not_run", STOPPED)
        except client.NoAnswer:
            result = client.Result("not_run", BUDGET) if time.monotonic() >= self.end else \
                client.Result("fail", f"no answer within {ctx.deadline - began:.0f} s")
        except client.TooLarge:
            result = client.Result("fail", f"the reply is larger than {self.limits.max_reply // 2 ** 20} MiB")
        except client.KeyRefused:
            result = client.Result("fail", client.KEY_REFUSED)
        except Exception:                      # a reply in a shape no check expected: the row fails, the run goes on
            result = client.Result("fail", "the reply could not be read")
        result.ms = round((time.monotonic() - began) * 1000)
        return result


def _where(host, port) -> str:
    kind = client.where(host)
    if kind != "here":
        return "address is a name" if kind == "name" else "not on this computer"
    return f"[{host}]:{port}" if ":" in host else f"{host}:{port}"


def _provided_entries() -> dict:
    """{endpoint: catalog key} of what this computer's own providers load instead of rows.json's entry: speech
    recognition on a Mac loads whisper.cpp's file, not the Spark's checkpoint (MS-21); the local model on a Mac the
    8-bit file made there, not the Spark's FP8 file (MS-24b). Nothing on Linux."""
    from ... import machine
    out = {}
    for service, provider, endpoint, entry in (("voice", "whisper-cpp-asr", "asr", "whisper-large-v3-turbo-ggml"),
                                               ("model", "llama-cpp", "model", "qwen3-30b-a3b-instruct-2507-q8_0")):
        try:
            found = machine.current().providers.availability(service, label=service)
        except machine.NotOnThisMachine:
            return {}
        if found.ok and getattr(found.provider, "id", "") == provider:
            out[endpoint] = entry
    return out


def probe(names, *, offline=False, endpoints=None, listeners=None, limits=None, reference=None, expected=None,
          only=None, searxng_config_dir=None, keys=None, random_weights=False) -> dict:
    """The report of the rows of the services `names` (stack service names) against their providers. `endpoints`
    ({endpoint: (host, port)}, the host an IP address) replaces where the product finds them; `listeners` (port ->
    [(address, uid)] or None) replaces monitor.listeners; `reference` ({served id: reference}) replaces the packaged
    X6 references; `expected` ({endpoint: catalog key}) replaces rows.json's entries; `only` limits the rows (with
    the rows they need); `keys` ({service: key text, or a path (os.PathLike) to a key file read by the product's
    rule for that service}) replaces the key the product reads: never printed, and sent only after the same owner
    check. `random_weights`: the model has random weights (the tiny test model of MS-24t): its tool-call row asks the
    structure of the runtime's own grammar (model.py). Opens nothing for writing; ValueError for an unknown name or
    rows.json broken."""
    names = list(dict.fromkeys(names))
    unknown = [name for name in names if name not in SERVICES]
    if unknown:
        raise ValueError(f"unknown service {', '.join(unknown)} (one of {', '.join(SERVICES)})")
    data = load_rows()
    limits = limits or Limits()
    if listeners is None:
        from ...resources import monitor
        listeners = monitor.listeners
    run = _Run(data, offline=offline, listeners=listeners, limits=limits, reference=reference,
               expected={**data["entries"], **_provided_entries(), **(expected or {})}, wanted=_wanted(data["rows"], only),
               config_dir=searxng_config_dir, given=dict(keys or {}), random_weights=random_weights)
    given = dict(endpoints or {})
    services = []
    for name in names:
        points = [e for e in ENDPOINTS if data["endpoints"][e]["service"] == name]
        where = {**_found([e for e in points if e not in given]), **given}
        states, results = [], []
        for point in points:
            host, port = where[point]
            state, found = run.endpoint(name, point, host, port)
            states.append(state)
            results += found
        state = states[0] if len(set(states)) == 1 else "partly running"
        services.append({"service": name, "state": state,
                         "endpoints": {p: _where(*where[p]) for p in points}, "results": results})
    every = [r for s in services for r in s["results"]]
    report = {"format": FORMAT, "rows_version": data["version"], "neuroscifi": _version(),
              **({"random_weights": True} if random_weights else {}),
              "date": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
              "platform": {"system": platform.system(), "machine": platform.machine()}, "offline": bool(offline),
              "services": services, "tokenize": list(run.tokenize),
              "summary": {status: sum(1 for r in every if r["status"] == status) for status in STATUSES},
              "required_not_passed": [f"{r['row']}:{r['endpoint']}" for r in every
                                      if r["required"] and r["status"] in ("fail", "not_run", "cannot_check")],
              "limitations": sorted({f"{r['row']} on {r['endpoint']}: {r['detail']}" for r in every
                                     if r["status"] == "cannot_check"})}
    report["exit"] = exit_code(report)
    return report


def _version() -> str:
    from ... import __version__
    return __version__


def exit_code(report) -> int:
    """0: every required row passed (skipped and not applicable allowed); 3: a required row failed; 4: nothing
    failed but a required row did not run or could not be checked; 2: nothing was checked."""
    every = [r for s in report["services"] for r in s["results"]]
    required = [r["status"] for r in every if r["required"]]
    if not every:
        return 2
    if "fail" in required:
        return 3
    if "not_run" in required or "cannot_check" in required:
        return 4
    return 0


def _ref(row, endpoint, many):
    return f"{row}, {endpoint}" if many else row


def _line(r, many, titles) -> str:
    detail = r["detail"]
    if r["status"] == "not_run" and detail.startswith("needs "):
        needed = detail[len("needs "):]
        detail = f"it needs check {needed} to pass first, which checks that {titles.get(needed, needed)}"
    return f"{detail} ({_ref(r['row'], r['endpoint'], many)})."


def plain(report) -> list[str]:
    """The report as plain lines: one per service, one per required row that did not pass, the optional rows that
    failed, and the result. A row that waits for another says, in the other row's own words, what it waits for."""
    titles = {row["id"]: row["title"] for row in load_rows()["rows"]}
    out = ["Checking the services against what NeuroSciFi needs from them.",
           ("Nothing is started or changed, and only a search engine that fails the control M7 is stopped "
            "(decision D1). The checks move the services' counters and caches." if report.get("m7") else
            "Nothing is started, stopped or changed. The checks move the services' counters and caches."), ""]
    words = {"not running": "Not running. Its checks did not run. Nothing was started.",
             "loading": "Loading. Its checks did not run. Nothing was started.",
             "not answering": "Not answering its health check. Its checks did not run.",
             "not on this computer": "Not on this computer. Its checks run only against a service here.",
             "address is a name": "Its address is a name, not a number such as 127.0.0.1. Nothing was sent.",
             "not checked": "Not checked: the time budget ran out."}
    labels = {"fail": "Failed", "cannot_check": "Could not check", "not_run": "Did not run"}
    for service in report["services"]:
        name, results = service["service"], service["results"]
        many = len(service["endpoints"]) > 1
        if service["state"] in words:
            out.append(f"  {name:<8} {words[service['state']]}")
            continue
        counted = [r for r in results if r["status"] != "not_applicable"]
        count = {s: sum(1 for r in counted if r["status"] == s) for s in STATUSES}
        text = f"{count['pass']} of {len(counted)} checks passed."
        text += f" {count['fail']} failed." if count["fail"] else ""
        text += f" {count['cannot_check']} could not be checked." if count["cannot_check"] else ""
        text += f" {count['not_run']} did not run." if count["not_run"] else ""
        if count["skipped"]:
            ids = ", ".join(sorted({r["row"] for r in counted if r["status"] == "skipped"}))
            text += f" {count['skipped']} skipped: it reaches the internet ({ids}, --offline)."
        out.append(f"  {name:<8} {text}")
        down = {r["endpoint"] for r in results if r["status"] == "not_run" and r["detail"] in STATE_WORDS.values()}
        for point in sorted(down, key=ENDPOINTS.index):
            out.append(f"{INDENT}Not running or not ready: {point}. Its checks did not run.")
        for r in results:
            if r["required"] and r["status"] in labels and r["endpoint"] not in down:
                out.append(f"{INDENT}{labels[r['status']]}: {_line(r, many, titles)}")
        for r in results:
            if not r["required"] and r["status"] == "fail":
                out.append(f"{INDENT}Optional: {_line(r, many, titles)}")
    out += ["", CLOSING[exit_code(report)]]
    return out


__all__ = ["CHECK_MODULES", "ENDPOINTS", "FORMAT", "Limits", "ROW_IDS", "SERVICES", "STATUSES", "endpoints",
           "exit_code", "load_rows", "plain", "probe"]

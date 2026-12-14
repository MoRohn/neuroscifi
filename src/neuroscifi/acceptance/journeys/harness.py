"""What the three journeys share: a throwaway individual with its Pocket store, the fixture hosts that serve the
synthetic pages, the stand-in search providers, the ordinary entry points (Pocket's research route, the console's
handlers, `nsf` commands), the research worker, Presence readings, restarts in new processes, and sanitizing.

Everything here is test scaffolding labelled SIMULATED: no live model is called (research has no answer model
configured; action tasks use the evaluator's deterministic stand-in, acceptance/nervous/standin.py), no real network is
reachable (FixtureWeb's resolver knows only the synthetic hosts), and every path, host and name is synthetic.
"""
from __future__ import annotations

from contextlib import closing, contextmanager, redirect_stderr, redirect_stdout
from datetime import datetime, timezone
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
from types import SimpleNamespace

SIMULATED = "simulated: stand-in model, fixture hosts, throwaway individual"
RECORDING_LABEL = "simulated: stand-in model"
CHILD_TIMEOUT = 600


# ---- the individual ------------------------------------------------------------------------------------------------

def individual_path(root: Path) -> Path:
    return Path(root) / "individual.sqlite"


def pocket_path(root: Path) -> Path:
    return Path(root) / "mobile-private.sqlite"


def create(root: Path, now: float) -> Path:
    """A new individual with web access and Pocket research on (as `nsf setup` leaves them), the model's choice of the
    kind of research off (no answer model is configured; the wording rules choose), and its Pocket store."""
    from ...instance import store
    from ...pocket import server as bridge
    from ...webcortex import state
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    with closing(store.create(individual_path(root), now)) as db:
        state.set_config(db, {"enabled": True, "pocket_research": True, "min_domain_interval": 0.0,
                              "kind_choice": False}, now)
    bridge.Store(pocket_path(root))
    return individual_path(root)


def open_db(root: Path):
    """The individual, opened as every `nsf` command opens it; closed when the `with` block ends."""
    from ...instance import store
    return closing(store.open_existing(individual_path(root)))


def pair_phone(root: Path) -> str:
    """The owner's own phone: paired with the owner's Pocket (its credential) and marked as the owner's own device, as
    `nsf pocket own LABEL` does. The journey is one person on their console and their phone; an unmarked phone reads
    only what its own questions produced (lane f4), so it would not see what the owner's monitor read."""
    from ...pocket import server as bridge
    store = bridge.Store(pocket_path(root))
    token = store.pair()
    label = store.pairings()[-1][0]
    assert store.own(label), label
    return token


def pocket_ask(root: Path, token: str, objective: str) -> tuple[int, dict]:
    """Pocket's research route (`POST /api/research_submit`), called as the bridge's handler calls it."""
    from ...pocket import server as bridge
    server = SimpleNamespace(store=bridge.Store(pocket_path(root)), instance_db=str(individual_path(root)))
    return bridge.research(server, token, "research_submit", {"objective": objective})


def console(db, now=None) -> SimpleNamespace:
    """The console's handler context (console/server.py: `c.db`, `c.now`)."""
    return SimpleNamespace(db=db, now=time.time() if now is None else now)


def nsf(argv: list, root: Path, *, as_json=False) -> tuple[int, dict | None, str]:
    """One `nsf` command in this process against the individual: (exit code, its JSON answer or None, stderr).
    `as_json` adds `--json` (the artifact and nervous commands print words without it; web and forget print JSON)."""
    from ... import cli
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        try:
            code = cli.main([*argv, "--db", str(individual_path(root)), *(["--json"] if as_json else [])])
        except SystemExit as stop:          # a usage error: the command never ran
            code = stop.code if isinstance(stop.code, int) else 2
    try:
        value = json.loads(out.getvalue())
    except ValueError:
        value = None
    return code, value, err.getvalue().strip()


def copy_root(root: Path, to: Path) -> Path:
    """The individual and everything beside it, copied while no process has it open (a control starts from here)."""
    shutil.copytree(root, to)
    return Path(to)


# ---- the fixture hosts and the stand-in search -----------------------------------------------------------------------

def iso(t: float) -> str:
    return datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def render(page: dict, url: str) -> tuple[bytes, str, dict]:
    """(body, content type, headers) of a synthetic page in its format."""
    title, when = page["title"], iso(page["published"])
    sentences = page.get("sentences") or [page.get("sentence", "")]
    fmt = page.get("format", "html")
    if fmt == "atom_list":
        entries = "".join(f"<entry><title>{e['title']}</title><link href=\"{url_of(e)}\"/><id>{url_of(e)}</id>"
                          f"<published>{iso(e['published'])}</published><updated>{iso(e['published'])}</updated>"
                          f"<summary>{e['sentence']}</summary></entry>" for e in page["entries"])
        return ("<?xml version=\"1.0\" encoding=\"utf-8\"?><feed xmlns=\"http://www.w3.org/2005/Atom\">"
                f"<title>{title}</title><updated>{when}</updated>{entries}</feed>").encode(), "application/atom+xml", {}
    if fmt == "text":
        stamp = datetime.fromtimestamp(page["published"], timezone.utc).strftime("%a, %d %b %Y %H:%M:%S GMT")
        return (f"{title}\n\n" + "\n".join(sentences) + "\n").encode(), "text/plain; charset=utf-8", \
            {"Last-Modified": stamp}
    if fmt == "feed":
        body = ("<?xml version=\"1.0\" encoding=\"utf-8\"?><feed xmlns=\"http://www.w3.org/2005/Atom\">"
                f"<title>{title}</title><updated>{when}</updated><entry><title>{title}</title>"
                f"<link href=\"{url}\"/><published>{when}</published><updated>{when}</updated>"
                f"<summary>{' '.join(sentences)}</summary></entry></feed>")
        return body.encode(), "application/atom+xml", {}
    head = f"<html><head><title>{title}</title><meta property='article:published_time' content='{when}'></head>"
    if fmt == "table":
        rows = "".join(f"<tr><td>{when[:10]}</td><td>{s}</td></tr>" for s in sentences)
        return (head + f"<body><h1>{title}</h1><table><tr><th>Date</th><th>Update</th></tr>{rows}</table>"
                       "</body></html>").encode(), "text/html; charset=utf-8", {}
    paragraphs = "".join(f"<p>{s}</p>" for s in sentences)
    return (head + f"<body><article><h1>{title}</h1>{paragraphs}</article></body></html>").encode(), \
        "text/html; charset=utf-8", {}


def url_of(page: dict) -> str:
    return f"http://{page['host']}{page['path']}"


@contextmanager
def fixture_web(*page_lists):
    """A started FixtureWeb serving every page given (its resolver knows only these synthetic hosts)."""
    from ...webcortex.fixtureweb import FixtureWeb
    web = FixtureWeb()
    for pages in page_lists:
        for page in pages:
            body, kind, headers = render(page, url_of(page))
            web.add(page["host"], page["path"], body, content_type=kind, headers=headers)
    web.start()
    try:
        yield web
    finally:
        web.stop()


def corpus(pages):
    """The stand-in for the search engines of a research task: BM25 over the pages' titles and text (the provider the
    repository's offline tests and benchmark use)."""
    from ...webcortex.providers.corpus import CorpusProvider
    return CorpusProvider([{"url": url_of(p), "title": p["title"],
                            "snippet": " ".join(p.get("sentences") or [p.get("sentence", "")])[:160],
                            "published_at": p["published"]} for p in pages])


def feed_page(feed: dict, updates) -> dict:
    """The owner's news feed as a page: an Atom document listing every planted update (newest first)."""
    return dict(feed, format="atom_list", published=max(u["published"] for u in updates),
                entries=sorted(updates, key=lambda u: -u["published"]))


def work(root: Path, web, providers) -> dict:
    """The research worker (`nsf web work --once`'s loop) with the fixture hosts and stand-in providers."""
    from ...webcortex import scheduler
    return scheduler.work(str(individual_path(root)), once=True, fixture=web, providers=providers, idle=False)


def timer_pass(db, root: Path, web, now) -> dict:
    """One timer pass (`nsf web tick`): due monitors run with the owner's feeds through the product's own feed reader
    (providers/feeds.FeedProvider, wired to the pass's fetcher as providers.build wires it), on the fixture hosts. No
    other search engine is built: nothing outside the fixture hosts could be asked."""
    from ...webcortex import scheduler, services, state
    from ...webcortex.providers.feeds import FeedProvider
    feed = FeedProvider(state.get_feeds(db), clock=time.time)
    built = services.build(db, individual_path(root), fixture=web, providers=[feed])
    feed.fetcher = built.fetcher
    try:
        return scheduler.tick(db, now, built)
    finally:
        built.close()


def outward_effects(db, web=None) -> dict:
    """The record of actual effects that would mean something was sent: operations that send something out (each
    grant's daily `outward` count), action tasks, and requests to the fixture hosts other than reads."""
    from ...nervous import record
    outward = db.execute("SELECT coalesce(sum(outward), 0) FROM nervous_usage").fetchone()[0] \
        if record.present(db, "nervous_usage") else 0
    acts = db.execute("SELECT count(*) FROM web_tasks WHERE mode='act'").fetchone()[0]
    sends = [] if web is None else [r for r in web.log if r["method"] not in ("GET", "HEAD")]
    return {"outward_operations": int(outward), "action_tasks": int(acts), "non_read_requests": len(sends)}


# ---- Presence -------------------------------------------------------------------------------------------------------

class Recorder:
    """The ordered Presence states of one journey (presence/aggregator.derive, the real one) with what was shown at
    each step. Host readings (memory pressure, services loading) are pinned to "ok" for the length of a reading, as the
    repository's Presence fixtures do, so a recording does not depend on this machine's load."""

    def __init__(self, start: float):
        self.start, self.steps = start, []

    def derive(self, db, root: Path, note: str, shown=None, *, family=None):
        from ...presence import aggregator
        saved = (aggregator._resource_level, aggregator._starting)
        aggregator._resource_level, aggregator._starting = (lambda: "ok"), (lambda db_path: [])
        aggregator._cache.clear()
        try:
            now = time.time()
            reading = aggregator.derive(db, individual_path(root), now, family=family)
        finally:
            aggregator._resource_level, aggregator._starting = saved
            aggregator._cache.clear()
        self.steps.append({"at": now, "note": note, "state": reading, "shown": shown})


# ---- restarts ---------------------------------------------------------------------------------------------------------

def in_new_process(module: str, function: str, **kwargs) -> dict:
    """`module.function(**kwargs)` in a NEW process (a restart: nothing of this process's memory is carried), its JSON
    result read from a file (the product may print)."""
    out = Path(kwargs["root"]) / f".result-{function}-{time.monotonic_ns()}.json"
    code = ("import json, sys; from importlib import import_module; "
            "kw = json.loads(sys.argv[3]); r = getattr(import_module(sys.argv[1]), sys.argv[2])(**kw); "
            "open(sys.argv[4], 'w').write(json.dumps(r, default=str))")
    env = dict(os.environ)
    src = str(Path(__file__).resolve().parents[3])
    env["PYTHONPATH"] = src + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
    proc = subprocess.run([sys.executable, "-c", code, module, function, json.dumps(kwargs, default=str), str(out)],
                          capture_output=True, text=True, env=env, timeout=CHILD_TIMEOUT)
    if proc.returncode != 0:
        raise RuntimeError(f"{function} failed in its process ({proc.returncode}): {proc.stderr.strip()[-3000:]}")
    try:
        return json.loads(out.read_text())
    finally:
        out.unlink(missing_ok=True)


# ---- sanitizing ---------------------------------------------------------------------------------------------------------

TIME_KEYS = ("since", "as_of", "ts")


def sanitize(value, *, start: float, root: Path | None = None, ids=(), names=None):
    """A recording's form: task ids as task-N (in the order given), times as seconds after the journey started, the
    scratch folder as /home/owner, the Pocket family digest and other given names replaced."""
    text = json.dumps(value, sort_keys=True, default=str)
    if root is not None:
        text = text.replace(str(Path(root).resolve()), "/home/owner").replace(str(root), "/home/owner")
    for n, task_id in enumerate(ids, 1):
        text = text.replace(str(task_id), f"task-{n}")
    for old, new in (names or {}).items():
        text = text.replace(old, new)
    out = json.loads(text)

    def walk(x):
        if isinstance(x, dict):
            return {k: (round(v - start, 1) if isinstance(v, (int, float)) and not isinstance(v, bool)
                        and (k in TIME_KEYS or k.endswith("_at")) and v > 1e9 else walk(v)) for k, v in x.items()}
        if isinstance(x, list):
            return [walk(v) for v in x]
        return x
    return walk(out)


def recording(rec: Recorder, *, journey: str, seed: int, root: Path, ids, names=None) -> dict:
    """The website's recording of one seed (lane j2): the ordered Presence states in the form of
    tests/presence/fixtures/sequences.json (`now` in ms after the start, `note`, `state`) with what was shown."""
    steps = []
    for step in rec.steps:
        state = {k: v for k, v in step["state"].items() if k not in ("version", "seq", "ts")}
        steps.append({"now": int(round((step["at"] - rec.start) * 1000)), "note": step["note"],
                      "state": sanitize(state, start=rec.start, root=root, ids=ids, names=names),
                      "shown": sanitize(step["shown"], start=rec.start, root=root, ids=ids, names=names)})
    return {"label": RECORDING_LABEL, "journey": journey, "seed": seed, "simulated": True,
            "note": "every path, host and name is synthetic; times are seconds after the journey started",
            "steps": steps}


def check(checks: dict, name: str, ok, evidence) -> bool:
    """Record one assertion of the answer key with its evidence; a step that could not run is not met."""
    checks[name] = {"met": bool(ok), "evidence": evidence}
    return bool(ok)

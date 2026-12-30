"""What the tests of looking outside share: a class whose skill failed its trials, the owner's recorded enablement of
autonomous research, and a fixture web with a stand-in for the search engines. No network."""
from html import escape

import chainkit as ck
from neuroscifi.growth import process, queue, steps
from neuroscifi.growth import store as growth
from neuroscifi.nervous import trials
from neuroscifi.webcortex import autonomy, orchestrator, services, state
from neuroscifi.webcortex.providers.corpus import CorpusProvider

RUN = trials._run
MANUAL = ("docs.python.org", "/3/library/rename.html")
SAYS = ["The python manual for move files lists the edge cases of a folder with many files.",
        "A move of files in a folder fails when there are spaces in file names and the name is not quoted.",
        "The python manual says that move files in a folder also covers non-ASCII file names."]


def world(tmp_path, monkeypatch, **rest):
    w = ck.World(tmp_path, monkeypatch, **({"enabled": True} | rest))
    state.set_config(w.db, {"enabled": True, "min_domain_interval": 0.0}, w.clock())
    return w


def allow(w):
    autonomy.enable(w.db, w.clock())


def failed(w, monkeypatch):
    """A skill is built of three moves (each made after a read), fails its trials and is retired."""
    for a, b in ck.RENAMES[:3]:
        said, files, goal, calls = ck.typed.renaming(a, b)
        assert w.ask(said, files, goal, [ck.typed.read(a), *calls]).outcome == "verified"
    monkeypatch.setattr(trials, "_run", lambda *a: (False, 1, {"post": 0}))
    advance(w, research=0)
    advance(w, research=0)                          # (the same lessons again: held `suppressed`, as ever)
    monkeypatch.setattr(trials, "_run", RUN)
    assert w.skills()[0]["state"] == "retired"


def advance(w, *, research=2, mode="rest", **kw):
    return steps.advance(w.db, holder=ck.WORKER, left=lambda: 600.0, cap=400, research=research, seconds=60.0,
                         clock=lambda: process.Clock(w.clock(), w.machine.mono, w.machine.boot), tz=ck.timezone.utc,
                         mode=mode, owner_ref=kw.pop("owner_ref", ck.growthkit.PERIOD), **kw)


def look(w):
    """The opportunity to look outside."""
    found = [o for o in growth.opportunities(w.db) if o["kind"] == "research"]
    assert len(found) == 1, found
    return found[0]


def kinds(w):
    return [(s["kind"], s["state"]) for s in queue.steps(w.db, opportunity_id=look(w)["id"])]


def tasks(w):
    return [dict(zip(("id", "objective", "status"), r)) for r in w.db.execute(
        "SELECT id, objective, status FROM web_tasks WHERE origin='curiosity' ORDER BY rowid")]


def page(says):
    return "<html><head><title>move files</title></head><body><article>" + "".join(
        f"<p>{escape(p)}</p>" for p in says) + "</article></body></html>"


class Corpus(CorpusProvider):
    """The stand-in for the engines, which keeps every query it is asked."""

    asked: list

    def search(self, query, *args, **kw):
        self.asked.append(query.text)
        return super().search(query, *args, **kw)


def research(w, web, pages, *, down=False):
    """Run the one queued research task against `pages` ({(host, path): paragraphs}); returns the queries sent."""
    for (host, path), says in pages.items():
        web.add(host, path, page(says))
    engine = Corpus([] if down else [{"url": f"http://{h}{p}", "title": "python move files folder manual",
                                      "snippet": " ".join(s)[:160]} for (h, p), s in pages.items()])
    engine.asked = []
    (task,) = [t for t in tasks(w) if t["status"] == "queued"]
    orchestrator.run(w.db, task["id"], services.build(w.db, w.path, fixture=web, providers=[engine], clock=w.clock))
    return engine.asked


def looked(w, web, pages, **kw):
    """Submit, retrieve and read: the whole look outside."""
    assert advance(w)["steps"] == 1
    asked = research(w, web, pages, **kw)
    w.machine.awake(3600)
    advance(w)
    return asked


def rows(w, table):
    return w.db.execute(f"SELECT * FROM {table} ORDER BY rowid").fetchall()

"""growth/discovery.py, the storage part: where research found something, and never the text."""
import sqlite3

import pytest

import growthkit as kit
import lookkit as lk
from neuroscifi.growth import discovery, outside, vocab
from neuroscifi.growth import store as growth
from neuroscifi.instance.errors import Conflict, ValidationError
from neuroscifi.webcortex import orchestrator, services
from neuroscifi.webcortex.fixtureweb import FixtureWeb


@pytest.fixture
def db(tmp_path):
    db = kit.individual(tmp_path / "i.sqlite")
    yield db
    db.close()


def test_a_source_is_written_once_per_version_with_every_task_that_retrieved_it(db):
    a, b = kit.task(db, 1), kit.task(db, 2)
    first = kit.source(db, 1, a, license="MIT", hints=[["edge_case", 3], ["workflow", 0, 5]])
    assert kit.source(db, 1, b, license="unknown") == first
    (held,) = discovery.sources(db)
    assert (held["license"], held["status"], held["hints"]) == ("MIT", "provisional", [["edge_case", 3], ["workflow", 0, 5]])
    assert {r for _, _, r in growth.refs(db, "source", first)} == {a, b}
    newer = kit.source(db, 1, a, version="1.3.0", content_digest="f" * 64)
    assert newer != first and len(discovery.sources(db, status="provisional")) == 2


def test_the_same_text_elsewhere_is_written_as_unchanged(db):
    task = kit.task(db, 1)
    kit.source(db, 1, task)
    kit.source(db, 2, task, content_digest=f"{1:064x}")
    assert [s["status"] for s in discovery.sources(db)] == ["provisional", "unchanged"]


def test_the_moves_of_a_source(db):
    task, n = kit.task(db, 1), 0
    for old in vocab.SOURCE_STATES:
        for new in vocab.SOURCE_STATES:
            if old == new:
                continue
            n += 1
            sid = kit.source(db, n, task, status=old)
            if (old, new) in vocab.SOURCE_TRANSITIONS:
                discovery.set_status(db, sid, old, new)
                with pytest.raises(Conflict):
                    discovery.set_status(db, sid, old, new)
            else:
                with pytest.raises(ValidationError):
                    discovery.set_status(db, sid, old, new)
                with pytest.raises(sqlite3.IntegrityError):
                    kit.write(db, "UPDATE growth_sources SET status=? WHERE id=?", (new, sid))


@pytest.mark.parametrize("change", [
    {"type": "blog"}, {"evidence": "hearsay"}, {"license": "Do what you like"}, {"status": "liked"},
    {"hints": [["edge_case", 99]]}, {"hints": [["edge_case"]]}, {"hints": [["edge_case", True]]},
    {"hints": [["idea", 1]]}, {"url": "file:///etc/passwd"}, {"url": "https://example.org/a b"},
    {"version": "1.0 (see notes)"}, {"upstream": "example"}, {"content_digest": "short"},
])
def test_no_text_of_a_page_is_stored(db, change):
    task = kit.task(db, 1)
    with pytest.raises((ValidationError, sqlite3.IntegrityError)):
        kit.source(db, 1, task, **change)
    assert discovery.sources(db) == [] and kit.refs(db) == set()


# ---- what a page's evidence label says ---------------------------------------------------------------------------------

@pytest.fixture
def looking(tmp_path, monkeypatch):
    """A world whose one look outside was submitted, and `read(network)`: its task done over the fixture web by services
    that say so, and the sources the harvest wrote."""
    w = lk.world(tmp_path, monkeypatch)
    lk.failed(w, monkeypatch)
    lk.allow(w)
    web = FixtureWeb().start()
    build = services.build

    def read(network=None, before=lambda: None):
        def built(*args, **kwargs):
            made = build(*args, **kwargs)
            if network is not None:
                made.network = network
            return made
        monkeypatch.setattr(services, "build", built)
        assert lk.advance(w)["steps"] == 1
        lk.research(w, web, {lk.MANUAL: lk.SAYS})
        before()
        w.machine.awake(3600)
        lk.advance(w)
        return discovery.sources(w.db)
    yield w, read
    web.stop()
    w.db.close()


def test_a_page_of_the_stand_in_web_is_never_called_live(looking):
    _w, read = looking
    assert [s["evidence"] for s in read()] == ["simulated"]


def test_a_page_read_over_the_real_network_is_live_and_one_from_the_cache_is_cached(looking):
    w, read = looking
    assert [s["evidence"] for s in read(network=True)] == ["live"]
    (task,) = [t["id"] for t in lk.tasks(w)]
    (page,) = [p for p in orchestrator.state.sources(w.db, task)]
    assert outside.evidence(w.db, task, page) == "live"
    assert outside.evidence(w.db, task, page | {"retrieval_mode": "cache"}) == "cached"


def test_a_page_whose_origin_was_not_recorded_or_was_once_a_stand_ins_is_not_live(looking):
    w, read = looking

    def forget_the_mark():
        kit.write(w.db, "UPDATE web_events SET detail=json_remove(detail, '$.network') WHERE kind='fetch'")
    assert [s["evidence"] for s in read(network=True, before=forget_the_mark)] == ["simulated"]
    (task,) = [t["id"] for t in lk.tasks(w)]
    (page,) = orchestrator.state.sources(w.db, task)
    kit.write(w.db, "INSERT INTO web_events(task_id, kind, detail, created_at) VALUES(?, 'fetch', ?, ?)",
              (task, kit.as_json({"source_id": page["id"], "network": True}), w.clock()))
    assert outside.evidence(w.db, task, page) == "simulated"         # (read again for real; the first read was not)
    assert outside.evidence(w.db, task, page | {"retrieval_mode": "cache"}) == "simulated"


@pytest.mark.parametrize("given", [{"fixture": "web"}, {"providers": []}, {"clock": lambda: kit.T0},
                                   {"sleep": lambda s: None}])
def test_only_services_with_nothing_put_in_their_place_say_they_use_the_network(tmp_path, given):
    db = kit.individual(tmp_path / "i.sqlite")
    web = FixtureWeb().start()
    try:
        real = services.build(db, tmp_path / "i.sqlite")
        other = services.build(db, tmp_path / "i.sqlite", **{k: web if v == "web" else v for k, v in given.items()})
        assert (real.network, other.network) == (True, False)
        real.close(), other.close()
    finally:
        web.stop()
        db.close()

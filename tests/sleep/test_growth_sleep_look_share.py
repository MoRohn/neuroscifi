"""A look outside of the night and Sleep's own practice share the night's exploration limit: a look takes one unit, and what
is left is practice's. No network: a stand-in web and searcher."""
import json
from pathlib import Path
import sys

import pytest

import sleep_testkit as sk

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "growth"))

import chainkit as ck  # noqa: E402
from chainkit import WINDOW  # noqa: E402
import lookkit as lk  # noqa: E402
from neuroscifi.instance import store  # noqa: E402
from neuroscifi.nervous import config as nervous_config, explore  # noqa: E402
from neuroscifi.webcortex import autonomy, scheduler  # noqa: E402
from neuroscifi.webcortex.fixtureweb import FixtureWeb  # noqa: E402

LIMIT = 3                                           # fewer than there is to practise: the last test shows it


@pytest.fixture
def world(tmp_path, monkeypatch):
    """A need worth a look, research on, Sleep's window open, its worker running, and the night's limit at LIMIT."""
    w = lk.world(tmp_path, monkeypatch)
    lk.failed(w, monkeypatch)
    lk.allow(w)
    sk.sleep_on(w.db)
    with store.write(w.db):
        nervous_config.write_row(w.db, nervous_config.NervousConfig(night_operations=LIMIT, night_operations_cap=LIMIT),
                                 w.clock(), by=nervous_config.OWNER_WRITERS[0])
    ck.until(w, WINDOW + 30)
    monkeypatch.setattr(scheduler, "worker_status", lambda *a, **k: {"running": True})
    real = autonomy.admission
    monkeypatch.setattr(autonomy, "admission", lambda *a, **k: real(*a, **k) if k.get("offered") else {
        "gate": None, "chosen": [], "refused": [], "rule": "unified", "path": k.get("path")})
    return w


def spent(world):
    """(the units looks took, those practice took) of the night's limit, from the records."""
    rows = [json.loads(d) for (d,) in world.db.execute("SELECT detail FROM web_events WHERE kind='decision' AND task_id IS NULL")]
    return (sum(r.get("growth", {}).get("night_look", 0) for r in rows),
            sum(((r.get("nervous") or {}).get("parts") or {}).get("explore", {}).get("practised", 0) for r in rows))


def test_with_room_left_a_look_takes_one_unit_and_practice_gets_the_rest(world):
    web = FixtureWeb().start()
    try:
        ck.night(world, passes=1)
        assert spent(world) == (1, 0) and explore.spent_today(world.db, world.clock()) == 1
        lk.research(world, web, {lk.MANUAL: lk.SAYS})
    finally:
        web.stop()
    assert ck.night(world)["state"] == "completed"
    assert spent(world) == (1, LIMIT - 1) and explore.spent_today(world.db, world.clock()) == LIMIT


def test_a_night_without_a_look_gives_practice_the_whole_limit(world):
    """The same night with research off: there is enough to practise to use the limit up, so the look is what took one."""
    autonomy.disable(world.db, world.clock())
    assert ck.night(world)["state"] == "completed"
    assert lk.tasks(world) == [] and spent(world) == (0, LIMIT)

"""The aggregator's Rest source (continual-learning I1b, spec section 12): while an open Rest period holds a learning
step, Presence shows it through an EXISTING activity, quietly (background). With Rest off, no period, no step in hand,
or a lease that is over, the state is byte for byte what it was without the source."""
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "growth"))

import growthkit as kit  # noqa: E402
from growthkit import BOOT, T0  # noqa: E402
from neuroscifi.growth import queue, vocab as growth_vocab  # noqa: E402
from neuroscifi.instance import store  # noqa: E402
from neuroscifi.presence import aggregator  # noqa: E402
from neuroscifi.rest import config, period  # noqa: E402


@pytest.fixture
def inst(tmp_path, monkeypatch):
    monkeypatch.setattr(aggregator, "_resource_level", lambda: "ok")
    monkeypatch.setattr(aggregator, "_starting", lambda db_path: [])
    monkeypatch.setattr(store, "write_allowed", lambda *a, **k: (True, None))
    aggregator._cache.clear()
    path = tmp_path / "i.sqlite"
    db = kit.individual(path)
    kit.task(db, 1)
    yield db, path
    db.close()
    aggregator._cache.clear()


def rest(db, enabled=True):
    with store.write(db):
        config.write_row(db, config.RestConfig(enabled=enabled), T0 - 100, by="owner:test")


def working(db, kind="induce", *, owner=None):
    """An open period, and a learning step leased for it."""
    period_id = period.open(db, "h:1:1:rest", entry="fallback", gap_seconds=1800, horizon_seconds=600,
                            forecast_id="gf_" + "0" * 32, now=T0 - 60, mono=100.0, boot=BOOT)
    oid = kit.opportunity(db, [("episode", kit.episode_id(1))])
    step = queue.add(db, oid, kind, 1, {}, T0 - 60)
    assert kit.lease(db, step, owner_ref=owner or f"period:{period_id}", now=T0 - 30)
    return period_id, step


def shown(db, path, now=T0):
    return [c for c in aggregator.derive(db, path, now)["activities"] if c["subsystem"] == "rest"]


@pytest.mark.parametrize("kind,activity", [("plan", "planning"), ("induce", "learning"), ("trial", "verifying"),
                                           ("gate", "verifying")])
def test_a_rest_step_in_hand_is_a_quiet_existing_activity(inst, kind, activity):
    db, path = inst
    rest(db)
    working(db, kind)
    (c,) = shown(db, path)
    assert (c["activity"], c["priority"]) == (activity, "background")
    assert c["detail"].startswith("Rest: ")


def test_every_step_kind_has_an_existing_activity(inst):
    assert set(aggregator.REST_ACTIVITY) == set(growth_vocab.STEP_KINDS)
    assert set(aggregator.REST_ACTIVITY.values()) <= set(aggregator.ACTIVITIES)


@pytest.mark.parametrize("change", ["rest_off", "no_step", "lease_over", "period_closed", "a_sleep_step"])
def test_otherwise_nothing_of_rest_is_shown(inst, change):
    db, path = inst
    rest(db)
    without = aggregator.derive(db, path, T0 + (1000 if change == "lease_over" else 0))["activities"]
    if change == "a_sleep_step":
        working(db, owner=kit.CYCLE)
    else:
        period_id, step = working(db)
        if change == "rest_off":
            rest(db, enabled=False)
        elif change == "no_step":
            queue.finish(db, step, kit.OWNER, "done", now=T0)
        elif change == "period_closed":
            period.close(db, period_id, "h:1:1:rest", "rest_off", T0)
    at = T0 + (1000 if change == "lease_over" else 0)
    assert shown(db, path, at) == []
    assert [c["activity"] for c in aggregator.derive(db, path, at)["activities"]] == [c["activity"] for c in without]


def test_a_family_device_sees_nothing_of_rest(inst):
    db, path = inst
    rest(db)
    working(db)
    state = aggregator.derive(db, path, T0, family="pocket:" + "d" * 16)
    assert [c for c in state["activities"] if c["subsystem"] == "rest"] == []

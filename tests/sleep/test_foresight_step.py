"""Foresight's Sleep sub-step `foresight.consolidate` (sleep/phases.py, its body foresight/learn.py sleep_step;
PREDICTIVE lane learn, item 1): in the plan only while foresight.mode is observe or above (absent reads off, so the
plan is what it was), phase B, probed with no local deadline; a whole night turns the resolved decision records into
a shadow version and adopts nothing; its probe is the version made since the cycle opened."""
import json
from pathlib import Path
import sys

import sleep_testkit as sk
from neuroscifi.foresight import config as foresight_config, store as foresight_store
from neuroscifi.foresight.relations import cues
from neuroscifi.sleep import cycle, refs

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "foresight"))
import synthetic  # noqa: E402

DAY = 86400.0
NIGHT = sk.T0 + DAY + 60                   # the next day's window, 08:01 UTC
SCOPE = synthetic.scope("records")
READ = synthetic.Situation(cues("acknowledged_only"), "fresh_read", allowed=("fresh_read", "retry", "ask", "finish"))


def _step(db, cycle_id):
    return db.execute("SELECT state, result FROM sleep_steps WHERE cycle_id=? AND step='foresight.consolidate'",
                      (cycle_id,)).fetchone()


def _planted(tmp_path, monkeypatch, mode="observe"):
    db = sk.create(tmp_path / "i.sqlite")
    synthetic.write(db, synthetic.stream(0, 9, [READ], scope=SCOPE, start=sk.T0))
    if mode:
        foresight_config.set_mode(db, mode)
    sk.sleep_on(db)
    sk.open_gate(monkeypatch)
    return db


def test_the_step_is_in_the_plan_only_while_foresight_is_on(tmp_path):
    db = sk.create(tmp_path / "i.sqlite")
    names = [s.step for s in cycle.plan(db)]
    assert "foresight.consolidate" not in names and names == [s.step for s in cycle.plan()]
    for mode, present in (("off", False), ("observe", True), ("shadow", True), ("active", True)):
        foresight_config.set_mode(db, mode)
        steps = [s for s in cycle.plan(db) if s.step == "foresight.consolidate"]
        assert bool(steps) is present, mode
        if present:
            (step,) = steps
            assert (step.phase, step.kind, step.local) == ("consolidate", "probed", False)
            assert step.probe is not None and len(step.step) <= cycle.MAX_STEP
            phase_b = [s.step for s in cycle.plan(db) if s.phase == "consolidate"]
            assert phase_b == ["sweep", "lists", "growth", "foresight.consolidate"]


def test_a_night_makes_a_shadow_version_and_adopts_nothing(tmp_path, monkeypatch):
    db = _planted(tmp_path, monkeypatch)
    out = sk.run_cycle(db, NIGHT, passes=20)
    assert out["state"] == "completed"
    state, result = _step(db, out["cycle"])
    assert state == "done" and json.loads(result) == {"n": 9, "made": 1}
    refs.checked(json.loads(result), strict=True)
    assert foresight_store.current(db, "shadow") is not None and foresight_store.current(db, "adopted") is None
    assert foresight_store.decisions(db, pending=True) == []
    # a second night has nothing pending: the step runs, makes nothing
    second = sk.run_cycle(db, NIGHT + DAY, passes=20)
    assert json.loads(_step(db, second["cycle"])[1]) == {"n": 0, "made": 0}
    assert len(foresight_store.versions(db)) == 1


def test_the_probe_finds_the_version_made_in_this_cycle(tmp_path, monkeypatch):
    from neuroscifi.foresight import learn
    db = _planted(tmp_path, monkeypatch)
    out = sk.run_cycle(db, NIGHT, passes=20)
    opened = cycle.get(db, out["cycle"])["opened_at"]
    assert learn.sleep_probe(db, opened) == {"n": 9, "made": 1}
    assert learn.sleep_probe(db, opened + DAY) is None


def test_with_foresight_off_a_night_leaves_the_records_pending(tmp_path, monkeypatch):
    db = _planted(tmp_path, monkeypatch, mode=None)
    out = sk.run_cycle(db, NIGHT, passes=20)
    assert out["state"] == "completed" and _step(db, out["cycle"]) is None
    assert foresight_store.versions(db) == [] and len(foresight_store.decisions(db, pending=True)) == 9

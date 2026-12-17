"""The nervous sub-steps in Sleep (NERVOUS SPEC 14.1 with AMENDMENTS F1; lane N11): registered in sleep/phases.py
the way the learning programme registered its night step, in the plan only while an action grant is live, the induction, trial and regression sub-steps `probed` with no
local deadline, each probe its own pass record. A whole night over real rename episodes ends with the induced skill
in use by itself, whatever the promotion setting, and the owner is never asked.

Setup enables Sleep for new individuals; without a grant the plan is exactly what it was."""
import json
import sys
from pathlib import Path

import sleep_testkit as sk
from neuroscifi.instance import store
from neuroscifi.sleep import config as sleep_config, cycle, refs

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "nervous"))
from nervous_skillkit import NAMES, Clock, rename, world  # noqa: E402
from neuroscifi.nervous import config, consolidate, policy, record  # noqa: E402

DAY = 86400.0
NIGHT = sk.T0 + DAY + 60                   # the next day's window, 08:01 UTC
NERVOUS = ["nervous.review", "nervous.induce", "nervous.trial.1", "nervous.trial.2", "nervous.trial.3",
           "nervous.promote", "nervous.regress", "nervous.regulate"]


def names(steps):
    return [s.step for s in steps]


def renamed(tmp_path, monkeypatch, *, promotion="owner"):
    db, path, ws = world(tmp_path)
    clock = Clock()
    for src, dst in NAMES[:3]:
        rename(db, path, ws, src, dst, clock=clock, policy=policy.ORIGINAL)
    if promotion != "owner":
        with store.write(db):
            config.write_row(db, config.NervousConfig(promotion=promotion), clock(), by="owner_cli")
    sk.sleep_on(db)
    sk.open_gate(monkeypatch)
    return db, path


def nervous_steps(db, cycle_id):
    return {s: (state, result) for s, state, result in db.execute(
        "SELECT step, state, result FROM sleep_steps WHERE cycle_id=? AND step LIKE 'nervous.%'", (cycle_id,))}


def test_without_setup_sleep_is_off_and_without_a_grant_the_plan_is_unchanged(tmp_path):
    db = sk.create(tmp_path / "i.sqlite")
    assert sleep_config.load(db).config.enabled is False
    assert not any(n.startswith("nervous.") for n in names(cycle.plan(db)))
    assert names(cycle.plan(db)) == names(cycle.plan())       # every step with a `when` out: the plan before


def test_with_a_grant_the_sub_steps_are_in_the_plan_probed_per_f1(tmp_path, monkeypatch):
    db, path = renamed(tmp_path, monkeypatch)
    steps = {s.step: s for s in cycle.plan(db) if s.step.startswith("nervous.")}
    assert sorted(steps) == sorted(NERVOUS)                      # nervous.promote whenever the nervous system is present
    assert {k: (s.phase, s.kind, s.local) for k, s in steps.items()} == {
        "nervous.review": ("reflect", "pure", True), "nervous.induce": ("consolidate", "probed", False),
        "nervous.trial.1": ("improve", "probed", False), "nervous.trial.2": ("improve", "probed", False),
        "nervous.trial.3": ("improve", "probed", False), "nervous.promote": ("improve", "own", True),
        "nervous.regress": ("validate", "probed", False),
        "nervous.regulate": ("validate", "own", True)}
    assert all(s.probe is not None for s in steps.values() if s.kind == "probed")
    assert all(len(name) <= cycle.MAX_STEP for name in NERVOUS)
    with store.write(db):
        config.write_row(db, config.NervousConfig(promotion="validated"), sk.T0, by="owner_cli")
    promote = [s for s in cycle.plan(db) if s.step == "nervous.promote"]
    assert [(s.phase, s.kind) for s in promote] == [("improve", "own")]


def test_a_whole_night_puts_the_skill_in_use_by_itself_and_asks_nothing(tmp_path, monkeypatch):
    db, path = renamed(tmp_path, monkeypatch)
    out = sk.run_cycle(db, NIGHT, passes=20)
    assert out["state"] == "completed"
    (skill,) = record.skills(db)
    assert skill["state"] == "active" and record.skills(db, state="active") == [skill]
    assert db.execute("SELECT count(*) FROM pending WHERE scope LIKE 'web:learning:skill:nk_%'").fetchone()[0] == 0
    steps = nervous_steps(db, out["cycle"])
    assert sorted(steps) == sorted(NERVOUS) and all(state == "done" for state, _ in steps.values())
    for _, result in steps.values():
        refs.checked(json.loads(result), strict=True)
    # each probed sub-step's probe is its own pass record: run again, it finds the record and does nothing more
    for name in ("nervous.induce", "nervous.trial.1", "nervous.regress"):
        before = db.execute("SELECT count(*) FROM web_events").fetchone()[0]
        assert consolidate.sleep_probe(db, out["cycle"], name) is not None
        assert consolidate.sleep_step(db, out["cycle"], name, NIGHT + 600) == \
            consolidate.sleep_probe(db, out["cycle"], name)
        assert db.execute("SELECT count(*) FROM web_events").fetchone()[0] == before
    # a second night finds nothing to induce and still asks nothing
    second = sk.run_cycle(db, NIGHT + DAY, passes=20)
    assert second["state"] == "completed"
    assert db.execute("SELECT count(*) FROM pending WHERE scope LIKE 'web:learning:skill:nk_%'").fetchone()[0] == 0
    assert len(record.skills(db)) == 1


def test_under_validated_the_night_promotes_the_eligible_skill(tmp_path, monkeypatch):
    db, path = renamed(tmp_path, monkeypatch, promotion="validated")
    out = sk.run_cycle(db, NIGHT, passes=20)
    assert out["state"] == "completed"
    (skill,) = record.skills(db)
    assert skill["state"] == "active"
    assert nervous_steps(db, out["cycle"])["nervous.promote"][0] == "done"
    assert db.execute("SELECT count(*) FROM pending WHERE scope LIKE 'web:%nk_%'").fetchone()[0] == 0


def test_a_grant_revoked_before_the_night_takes_the_sub_steps_out(tmp_path, monkeypatch):
    from neuroscifi.nervous import grants
    db, path = renamed(tmp_path, monkeypatch)
    grants.revoke_all(db, sk.T0 + 3600, by="owner_cli")
    out = sk.run_cycle(db, NIGHT, passes=20)
    assert out["state"] == "completed" and nervous_steps(db, out["cycle"]) == {}
    assert record.skills(db) == []

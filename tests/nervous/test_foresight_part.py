"""The part `foresight` of the nervous idle pass (nervous/consolidate.py; PREDICTIVE lane learn, items 1 and 7): with
foresight.mode absent or off the pass and its record are what they were (no part, no skip); at observe or above the
part turns the resolved decision records into a shadow version, its counts in the pass's one record, stopped by the
pass's budget, never adopting; and a skill exception goes from every version once its skill is retired or its steps
are cleared because a task it came from was forgotten."""
import json
from pathlib import Path
import sys

from nervous_skillkit import NAMES, Clock, rename, world
from neuroscifi.foresight import config as foresight_config, learn, store as foresight_store
from neuroscifi.foresight.relations import cues
from neuroscifi.instance import governance
from neuroscifi.nervous import consolidate, record, skills

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "foresight"))
import synthetic  # noqa: E402

SCOPE = synthetic.scope("records")
ACK, STALE = cues("acknowledged_only"), cues("stale")
ALLOWED = ("fresh_read", "retry", "ask", "finish")


def full(db, now, **kw):
    return consolidate.run_pass(db, now, consolidate.Budget(600), **kw)


def records(db):
    return [json.loads(t)["nervous"] for (t,) in db.execute(
        "SELECT detail FROM web_events WHERE kind='decision' AND task_id IS NULL AND "
        "json_extract(detail,'$.nervous') IS NOT NULL ORDER BY id")]


def planted(db, n=10, start=synthetic.T0):
    return synthetic.write(db, synthetic.stream(0, n, [synthetic.Situation(ACK, "fresh_read", allowed=ALLOWED)],
                                                scope=SCOPE, start=start))


def test_with_foresight_off_the_pass_and_its_record_are_what_they_were(tmp_path):
    db, path, ws = world(tmp_path)
    planted(db)
    clock = Clock()
    for mode in (None, "off"):
        if mode:
            foresight_config.set_mode(db, mode)
        rec = full(db, clock())
        assert "foresight" not in rec["parts"] and "foresight" not in rec["skipped"]
        ticks = iter(range(10_000))
        late = consolidate.run_pass(db, clock(), consolidate.Budget(4, clock=lambda: next(ticks)))
        assert "foresight" not in late["skipped"] and "regulate" in late["skipped"]
    assert foresight_store.versions(db) == [] and len(foresight_store.decisions(db, pending=True)) == 10
    assert all("foresight" not in r["parts"] for r in records(db))


def test_at_observe_the_part_makes_a_shadow_version_and_writes_its_counts_in_the_one_record(tmp_path):
    db, path, ws = world(tmp_path)
    planted(db, 12)
    foresight_config.set_mode(db, "observe")
    clock = Clock(synthetic.T0 + 3600)
    rec = full(db, clock())
    part = rec["parts"]["foresight"]
    assert part == {"records": 12, "spent": 12, "made": 1, "shadow": 1, "retired": 0, "exceptions": 0,
                    "dropped": 0}
    assert rec["wrote"] is True and records(db)[-1]["parts"]["foresight"] == part
    assert foresight_store.current(db, "shadow") is not None and foresight_store.current(db, "adopted") is None
    again = full(db, clock() + 60)                     # nothing pending: nothing made, nothing adopted
    assert again["parts"]["foresight"]["made"] == 0 and foresight_store.current(db, "adopted") is None


def test_the_part_is_skipped_when_the_pass_budget_is_spent(tmp_path):
    db, path, ws = world(tmp_path)
    planted(db)
    foresight_config.set_mode(db, "shadow")
    ticks = iter(range(10_000))
    rec = consolidate.run_pass(db, synthetic.T0 + 3600, consolidate.Budget(4, clock=lambda: next(ticks)))
    assert rec["skipped"]["foresight"] == "budget_spent" and "foresight" not in rec["parts"]
    assert len(foresight_store.decisions(db, pending=True)) == 10


def _reflex(skill, words, failed, at):
    return synthetic.record(scope=SCOPE, cues=cues(*words), chosen="use_reflex", at=at, point="skill_match",
                            allowed=("use_reflex", "fresh_read", "ask"), resolution="contradicted" if failed else
                            "supported", unresolved=failed, skill=skill, reflex_applies=True, source="checker")


def _skill_with_an_exception(tmp_path):
    """A real skill induced from three verified renames (put in use by the pass itself), then decisions under it that fail with `stale`
    and succeed without: the pass makes the exception; the owner adopts the version."""
    db, path, ws = world(tmp_path)
    clock = Clock()
    tasks = [rename(db, path, ws, src, dst, clock=clock)[0] for src, dst in NAMES[:3]]
    full(db, clock())
    (skill,) = record.skills(db)
    assert skill["state"] == "active"
    start = clock() + 60
    synthetic.write(db, [_reflex(skill["id"], ("stale",), True, start + i) for i in range(3)]
                    + [_reflex(skill["id"], ("acknowledged_only",), False, start + 10 + i) for i in range(3)])
    foresight_config.set_mode(db, "observe")
    clock.advance(3600)
    rec = full(db, clock())
    assert rec["parts"]["foresight"]["exceptions"] == 1
    shadow = foresight_store.current(db, "shadow")
    foresight_store.adopt(db, shadow, clock(), "owner")
    assert learn.skill_exceptions(db, SCOPE, skill["id"]) == (STALE,)
    return db, clock, skill["id"], tasks


def _exception_rows(db):
    return db.execute("SELECT count(*) FROM foresight_assoc WHERE kind='skill_exception'").fetchone()[0]


def test_a_retired_skills_exception_goes_from_every_version(tmp_path):
    db, clock, skill_id, _ = _skill_with_an_exception(tmp_path)
    assert consolidate.live_skills(db) == [skill_id]
    planted(db, 2, start=clock())                          # something new, so the pass also makes a candidate
    full(db, clock() + 60)
    assert learn.skill_exceptions(db, SCOPE, skill_id) == (STALE,)     # a usable skill keeps it
    skills.retire(db, skill_id, clock() + 120)
    assert consolidate.live_skills(db) == []
    rec = full(db, clock() + 180)
    assert rec["parts"]["foresight"]["dropped"] == 2                   # the adopted version's and the shadow's
    assert learn.skill_exceptions(db, SCOPE, skill_id) == () and _exception_rows(db) == 0
    assert learn.skill_exceptions(db, SCOPE, skill_id, which="shadow") == ()


def test_a_skill_whose_steps_were_cleared_by_a_forget_loses_its_exception(tmp_path):
    db, clock, skill_id, tasks = _skill_with_an_exception(tmp_path)
    governance.forget_research(db, tasks[0], clock() + 60)
    row = record.skill(db, skill_id)
    assert (row["state"], row["reason"], row["body"]) == ("retired", "source_forgotten", None)
    rec = full(db, clock() + 120)
    assert rec["parts"]["foresight"]["dropped"] == 1 and _exception_rows(db) == 0
    assert learn.skill_exceptions(db, SCOPE, skill_id) == ()

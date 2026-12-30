"""What a forget does to growth, through the forgets the product has: references go by trigger, what rested on them is
withdrawn, a removed project leaves no digest, and a deleted owner takes its own references."""
import pytest

import growthkit as kit
from growthkit import T0
from neuroscifi.growth import discovery, forecasts, methods, queue
from neuroscifi.growth import store as growth
from neuroscifi.instance import forgetting, governance
from neuroscifi.sleep import config, refs as sleep_refs


@pytest.fixture
def db(tmp_path):
    db = kit.individual(tmp_path / "i.sqlite")
    for n in (1, 2, 3):
        kit.task(db, n)
    yield db
    db.close()


def forget_task(db, n):
    out = governance.forget_research(db, kit.task_id(n), T0 + 100)
    assert out["status"] == "forgotten"
    return out


def test_forgetting_the_evidence_withdraws_what_rested_on_it(db):
    gone = kit.opportunity(db, [("episode", kit.episode_id(1))])
    half = kit.opportunity(db, [("episode", kit.episode_id(1)), ("episode", kit.episode_id(2))], effect_class="d" * 16)
    kept = kit.opportunity(db, [("episode", kit.episode_id(1))], effect_class="e" * 16)
    kit.walk(db, kept, *kit.TO_GATED, "active", "retained")
    done, waiting, held = (queue.add(db, gone, "trial", n, {}, T0) for n in (1, 2, 3))
    kit.lease(db, done)
    queue.finish(db, done, kit.OWNER, "done", now=T0)
    kit.lease(db, held)
    out = forget_task(db, 1)
    assert out["effects"]["growth"] == {"growth_withdrawn": 2, "growth_steps": 2}
    assert [growth.get(db, o)["state"] for o in (gone, half, kept)] == ["withdrawn", "noted", "lapsed"]
    assert growth.refs(db, "opportunity", half) == [("evidence", "episode", kit.episode_id(2))]
    assert [s["id"] for s in queue.steps(db)] == [done] and waiting
    assert "growth" not in forget_task(db, 3)["effects"]                    # nothing rested on it: not a word


@pytest.mark.parametrize("by", ["subject", "decided_by", "parent"])
def test_an_opportunity_of_a_skill_that_lost_its_body_is_withdrawn(db, by):
    kit.skill(db, 1, source=1)
    oid = kit.opportunity(db, [("episode", kit.episode_id(2))])
    if by == "subject":
        growth.add_ref(db, "opportunity", oid, "subject", "skill", kit.skill_id(1))
    if by == "parent":
        growth.update(db, oid, T0, parents=["skill:" + kit.skill_id(1)])
    expected = kit.forecast(db, opportunity_id=oid)
    kit.walk(db, oid, *kit.TO_GATED)
    if by == "decided_by":
        growth.decide(db, oid, "promote", "validated", T0, by="skill:" + kit.skill_id(1))
    growth.advance(db, oid, "gated", "active", T0)
    forget_task(db, 2 + 1)
    assert growth.get(db, oid)["state"] == "active" and forecasts.get(db, expected)["state"] == "open"
    assert forget_task(db, 1)["effects"]["growth"] == {"growth_withdrawn": 1, "growth_forecasts": 1}
    assert growth.get(db, oid)["state"] == "withdrawn" and forecasts.get(db, expected)["outcome"] == "unknown"


def test_every_reference_goes_with_what_it_names(db):
    kit.skill(db, 1)
    oid = kit.opportunity(db, [("episode", kit.episode_id(1))])
    kit.claim(db, 7, 1)
    kit.claim(db, 7, 2)
    named = [("evidence", "episode", kit.episode_id(1)), ("subject", "skill", kit.skill_id(1)),
             ("task", "task", kit.task_id(1)), ("knowledge", "knowledge", str(kit.knowledge(db, 12))),
             ("claim", "claim", f"{7:024x}")]
    for ref in named[1:]:
        growth.add_ref(db, "opportunity", oid, *ref)
    methods.link(db, kit.skill_id(1), "development", "cover", methods.active(db, "development", "cover", T0)[0])
    assert growth.refs(db, "opportunity", oid) == named
    kit.write(db, "DELETE FROM web_knowledge WHERE id=12")
    kit.write(db, "DELETE FROM nervous_skills WHERE id=?", (kit.skill_id(1),))
    assert methods.links(db) == []
    forget_task(db, 1)
    assert growth.refs(db, "opportunity", oid) == [named[-1]]                # task 2 holds the same claim id
    forget_task(db, 2)
    assert growth.refs(db, "opportunity", oid) == []


def test_a_deleted_row_takes_its_own_references(db):
    oid = kit.opportunity(db, [("episode", kit.episode_id(1))])
    step, fid = queue.add(db, oid, "plan", 1, {}, T0), kit.forecast(db)
    mid = methods.active(db, "development", "cover", T0)[0]
    sid = kit.source(db, 1, kit.task_id(2))
    for owner, i in (("step", step), ("forecast", fid), ("method", mid)):
        growth.add_ref(db, owner, i, "evidence", "episode", kit.episode_id(2))
    assert len(kit.rows(db, "growth_refs")) == 5
    for left, (table, i) in enumerate((("growth_opportunities", oid), ("growth_steps", step), ("growth_forecasts", fid),
                                       ("growth_methods", mid), ("growth_sources", sid)), 1):
        kit.write(db, f"DELETE FROM {table} WHERE id=?", (i,))
        assert len(kit.rows(db, "growth_refs")) == 5 - left, table


def test_a_source_goes_with_the_task_that_retrieved_it(db):
    kit.source(db, 1, kit.task_id(1))
    kept = kit.source(db, 2, kit.task_id(2))
    forget_task(db, 1)
    assert [s["id"] for s in discovery.sources(db)] == [kept]
    assert {ref for *_, ref in kit.refs(db)} == {kit.task_id(2)}


def test_a_source_that_goes_leaves_no_reference_that_names_it(db):
    oid = kit.opportunity(db, [("episode", kit.episode_id(2))])
    growth.add_ref(db, "opportunity", oid, "hint", "source", kit.source(db, 1, kit.task_id(1)))
    kept = kit.source(db, 2, kit.task_id(2))
    growth.add_ref(db, "opportunity", oid, "hint", "source", kept)
    forget_task(db, 1)
    assert growth.refs(db, "opportunity", oid, "hint") == [("hint", "source", kept)]


def test_a_removed_project_takes_its_opportunities_steps_and_open_forecasts_and_leaves_no_digest(db):
    kit.tag(db, "Harbour House", 1)
    kit.tag(db, "Allotment", 2)
    mine = kit.opportunity(db, [("episode", kit.episode_id(1))], project="Harbour House")
    other = kit.opportunity(db, [("episode", kit.episode_id(2))], project="Allotment", effect_class="d" * 16)
    waiting, known = kit.forecast(db, project="Harbour House"), kit.forecast(db, project="Harbour House")
    forecasts.resolve(db, known, "hit", T0 + 1)
    derived = kit.opportunity(db, [("skill", kit.skill(db, 1))], parent=mine, depth=1)
    done, _queued, theirs = (queue.add(db, o, "plan", n, {}, T0) for o, n in ((mine, 1), (mine, 2), (other, 1)))
    kit.lease(db, done)
    queue.finish(db, done, kit.OWNER, "done", now=T0)
    choice, answered = kit.forecast(db, opportunity_id=mine), kit.forecast(db, opportunity_id=derived)
    forecasts.resolve(db, answered, "miss", T0 + 1)
    growth.add_ref(db, "opportunity", other, "result", "opportunity", mine)
    out = forgetting.forget(db, "project", "Harbour House", T0 + 9)
    assert out["status"] == "forgotten" and out["effects"]["growth"] == 8
    assert [o["id"] for o in growth.opportunities(db)] == [other] and [s["id"] for s in queue.steps(db)] == [theirs]
    assert growth.get(db, other)["project_digest"] == growth.project_digest(db, "Allotment")
    assert growth.refs(db, "opportunity", other) == [("evidence", "episode", kit.episode_id(2))]
    assert len(kit.rows(db, "growth_refs")) == 1
    assert [(f["id"], f["project_digest"], f["outcome"]) for f in forecasts.forecasts(db)] == [(known, None, "hit")]
    assert None in {forecasts.get(db, waiting), forecasts.get(db, choice)}
    assert forgetting.forget(db, "project", "Harbour House", T0 + 10)["status"] == "absent"


def test_sleep_forgets_a_reference_to_an_opportunity_that_is_gone(db):
    oid = kit.opportunity(db, [("episode", kit.episode_id(1))])
    text = sleep_refs.ref("opportunity", oid)
    assert sleep_refs.is_held(db, text) and sleep_refs.checked({"opportunities": 1, "methods": [text]}, strict=True)
    _held, kept = governance._sleep_scrub(db)
    assert kept({"opened": [text, "review"]}) == {"opened": [text, "review"]}
    kit.write(db, "DELETE FROM growth_opportunities")
    _held, kept = governance._sleep_scrub(db)
    assert kept({"opened": [text, "review"]}) == {"opened": ["review"]} and not sleep_refs.is_held(db, text)


def test_a_removed_project_leaves_no_opportunity_named_in_a_nights_report(db):
    kit.tag(db, "Harbour House", 1)
    mine, other = kit.opportunity(db, [("episode", kit.episode_id(1))]), kit.opportunity(db, [("episode", kit.episode_id(2))])
    cycle = "slc_" + "2" * 32
    kit.write(db, "INSERT INTO sleep_cycles(id, opened_at, window_start, window_end, trigger, state, intensity, budget, "
                  "closed_at, close_reason) VALUES(?, ?, ?, ?, 'schedule', 'completed', 'standard', ?, ?, 'work_done')",
              (cycle, T0, T0, T0 + 60, kit.as_json(config.budget(config.SleepConfig()) | {"duration_minutes": 90}),
               T0 + 1))
    kit.write(db, "INSERT INTO sleep_steps(cycle_id, phase, step, state, started_at, finished_at, result) "
                  "VALUES(?, 'improve', 'growth', 'done', ?, ?, ?)",
              (cycle, T0, T0, kit.as_json({"opened": [f"opportunity:{mine}", f"opportunity:{other}"]})))
    assert forgetting.forget(db, "project", "Harbour House", T0 + 9)["status"] == "forgotten"
    assert kit.rows(db, "sleep_steps")[0].count(kit.as_json({"opened": [f"opportunity:{other}"]})) == 1

"""What a forget does to growth, through the forgets the product has: references go by trigger, what rested on them is
withdrawn, a removed project leaves no digest, and a deleted owner takes its own references."""
import pytest

import growthkit as kit
from growthkit import T0
from neuroscifi.growth import discovery, forecasts, methods, queue
from neuroscifi.growth import store as growth
from neuroscifi.instance import forgetting, governance
from neuroscifi.sleep import refs as sleep_refs
from neuroscifi.webcortex import projects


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


@pytest.mark.parametrize("by", ["subject", "decided_by"])
def test_an_opportunity_of_a_skill_that_lost_its_body_is_withdrawn(db, by):
    kit.skill(db, 1, source=1)
    oid = kit.opportunity(db, [("episode", kit.episode_id(2))])
    if by == "subject":
        growth.add_ref(db, "opportunity", oid, "subject", "skill", kit.skill_id(1))
    kit.walk(db, oid, *kit.TO_GATED)
    if by == "decided_by":
        growth.decide(db, oid, "promote", "validated", T0, by="skill:" + kit.skill_id(1))
    growth.advance(db, oid, "gated", "active", T0)
    forget_task(db, 2 + 1)
    assert growth.get(db, oid)["state"] == "active"
    forget_task(db, 1)
    assert growth.get(db, oid)["state"] == "withdrawn"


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


def test_a_removed_project_leaves_no_digest(db):
    projects.tag(db, "task", kit.task_id(1), "Harbour House")
    mine = kit.opportunity(db, [("episode", kit.episode_id(1))], project="Harbour House")
    other = kit.opportunity(db, [("episode", kit.episode_id(2))], project="Allotment", effect_class="d" * 16)
    waiting, known = kit.forecast(db, project="Harbour House"), kit.forecast(db, project="Harbour House")
    forecasts.resolve(db, known, "hit", T0 + 1)
    out = forgetting.forget(db, "project", "Harbour House", T0 + 9)
    assert out["status"] == "forgotten" and out["effects"]["growth"] == 3
    assert growth.get(db, mine)["project_digest"] is None and growth.get(db, mine)["state"] == "noted"
    assert growth.get(db, other)["project_digest"] == growth.project_digest(db, "Allotment")
    held = {f["id"]: (f["project_digest"], f["outcome"]) for f in forecasts.forecasts(db)}
    assert held == {waiting: (None, "unknown"), known: (None, "hit")}


def test_sleep_forgets_a_reference_to_an_opportunity_that_is_gone(db):
    oid = kit.opportunity(db, [("episode", kit.episode_id(1))])
    text = sleep_refs.ref("opportunity", oid)
    assert sleep_refs.is_held(db, text) and sleep_refs.checked({"opportunities": 1, "methods": [text]}, strict=True)
    _held, kept = governance._sleep_scrub(db)
    assert kept({"opened": [text, "review"]}) == {"opened": [text, "review"]}
    kit.write(db, "DELETE FROM growth_opportunities")
    _held, kept = governance._sleep_scrub(db)
    assert kept({"opened": [text, "review"]}) == {"opened": ["review"]} and not sleep_refs.is_held(db, text)

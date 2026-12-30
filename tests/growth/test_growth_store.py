"""growth/store.py: opportunities and their references. Every move of the table and none beside it, one open row per
thing, what was turned down stays down until its evidence changes, a decision and a retention answer once, and no text
of the owner's in any column."""
import sqlite3

import pytest

import growthkit as kit
from growthkit import DAY, T0
from neuroscifi.growth import store as growth, vocab
from neuroscifi.instance import store
from neuroscifi.instance.errors import Conflict, NotFound, ValidationError
from neuroscifi.webcortex import projects


@pytest.fixture
def db(tmp_path):
    db = kit.individual(tmp_path / "i.sqlite")
    kit.task(db, 1)
    kit.task(db, 2)
    kit.skill(db, 1, source=1)
    yield db
    db.close()


def noted(db, *episodes, **kw):
    return kit.opportunity(db, [("episode", kit.episode_id(n)) for n in episodes], **kw)


# The shortest way to each state.
PATHS = {"noted": (), "screened": ("screened",), "planned": kit.TO_GATED[:2], "building": kit.TO_GATED[:3],
         "testing": kit.TO_GATED[:4], "gated": kit.TO_GATED, "active": (*kit.TO_GATED, "active"),
         "retained": (*kit.TO_GATED, "active", "retained"), "lapsed": (*kit.TO_GATED, "active", "lapsed"),
         "rejected": ("rejected",), "inactive": ("inactive",), "expired": ("expired",), "withdrawn": ("withdrawn",)}


def test_every_move_of_the_table_is_made_and_every_other_is_refused_by_the_code_and_by_the_file(db):
    assert set(PATHS) == set(vocab.STATES)
    n = 0
    for old in vocab.STATES:
        for new in vocab.STATES:
            if old == new:
                continue
            n += 1
            oid = noted(db, 1, effect_class=f"{n:016x}")
            kit.walk(db, oid, *PATHS[old])
            if (old, new) in vocab.TRANSITIONS:
                growth.advance(db, oid, old, new, T0 + 1)
                assert growth.get(db, oid)["state"] == new
            else:
                with pytest.raises(ValidationError):
                    growth.advance(db, oid, old, new, T0 + 1)
                with pytest.raises(sqlite3.IntegrityError):
                    kit.write(db, "UPDATE growth_opportunities SET state=? WHERE id=?", (new, oid))
                assert growth.get(db, oid)["state"] == old


def test_a_move_is_a_compare_and_set_and_writes_the_columns_of_its_step(db):
    oid = noted(db, 1)
    growth.advance(db, oid, "noted", "screened", T0 + 5, next_step="plan", next_at=T0 + 60, hold="budget")
    held = growth.get(db, oid)
    assert (held["state"], held["next_step"], held["next_at"], held["hold"], held["updated_at"]) == \
        ("screened", "plan", T0 + 60, "budget", T0 + 5)
    with pytest.raises(Conflict):                              # another worker moved it already
        growth.advance(db, oid, "noted", "screened", T0 + 6)
    with pytest.raises(NotFound):
        growth.advance(db, "go_" + "f" * 32, "noted", "screened", T0)
    with pytest.raises(ValidationError):                       # a fixed column is no step's to write
        growth.advance(db, oid, "screened", "planned", T0, kind="composite")
    with pytest.raises(ValidationError):
        growth.update(db, oid, T0, state="active")
    growth.update(db, oid, T0 + 7, chosen="reuse", alternatives=[["reuse", 1], ["none", 0]])
    assert growth.get(db, oid)["alternatives"] == [["reuse", 1], ["none", 0]]


@pytest.mark.parametrize("stale", ["building", "testing", "gated"])
def test_a_plan_whose_pinned_version_changed_is_planned_again_until_it_is_decided(db, stale):
    oid = noted(db, 1)
    kit.walk(db, oid, *PATHS[stale])
    growth.advance(db, oid, stale, "planned", T0 + 1)
    assert growth.get(db, oid)["state"] == "planned"
    kit.walk(db, oid, *kit.TO_GATED[2:])
    growth.decide(db, oid, "promote", "validated", T0 + 2, by="skill:" + kit.skill_id(1))
    with pytest.raises(Conflict):
        growth.advance(db, oid, "gated", "planned", T0 + 3)
    with pytest.raises(sqlite3.IntegrityError, match="decided"):
        kit.write(db, "UPDATE growth_opportunities SET state='planned' WHERE id=?", (oid,))


def test_a_decision_and_a_retention_answer_are_written_once_and_the_decided_columns_stay(db):
    oid = noted(db, 1)
    kit.walk(db, oid, *kit.TO_GATED)
    growth.decide(db, oid, "promote", "validated", T0 + 2, by="skill:" + kit.skill_id(1))
    with pytest.raises(Conflict):
        growth.decide(db, oid, "refuse", "owner", T0 + 3)
    for column, value in (("decision", "refuse"), ("chosen", "adapt"), ("methods", '{"a":1}'), ("decided_at", T0)):
        with pytest.raises(sqlite3.IntegrityError, match="decided once"):
            kit.write(db, f"UPDATE growth_opportunities SET {column}=? WHERE id=?", (value, oid))
    growth.advance(db, oid, "gated", "active", T0 + 4)
    growth.retain(db, oid, "held", T0 + 40 * DAY)
    with pytest.raises(Conflict):
        growth.retain(db, oid, "lost", T0 + 41 * DAY)
    with pytest.raises(sqlite3.IntegrityError, match="answered once"):
        kit.write(db, "UPDATE growth_opportunities SET retention='lost' WHERE id=?", (oid,))
    with pytest.raises(ValidationError):
        growth.retain(db, oid, "maybe", T0)


def test_one_open_opportunity_stands_for_a_thing(db):
    first = growth.note(db, kind="atomic", source="retry", environment="files", env_class=kit.CLASS,
                        effect_class=kit.EFFECT, shape={}, evidence=[("episode", kit.episode_id(1))], now=T0)
    again = growth.note(db, kind="atomic", source="retry", environment="files", env_class=kit.CLASS,
                        effect_class=kit.EFFECT, shape={}, evidence=[("episode", kit.episode_id(2))], now=T0 + 1)
    assert first.new and again == (first.id, False)
    both = [("episode", kit.episode_id(n)) for n in (1, 2)]
    assert growth.refs(db, "opportunity", first.id) == [("evidence", *e) for e in both]
    assert growth.get(db, first.id)["evidence_digest"] == growth.evidence_digest(both)
    digest = growth.get(db, first.id)["digest"]
    with pytest.raises(sqlite3.IntegrityError):               # the file refuses a second one too
        kit.write(db, "INSERT INTO growth_opportunities(id, digest, kind, source, state, environment, env_class, "
                      "effect_class, shape, evidence_digest, created_at, updated_at) VALUES(?,?,'atomic','retry','noted',"
                      "'files',?,?,'{}',?,?,?)", ("go_" + "9" * 32, digest, kit.CLASS, kit.EFFECT, "0" * 32, T0, T0))


def test_what_was_turned_down_comes_back_only_on_new_evidence(db):
    first = noted(db, 1, counts={"files_create": 2})
    growth.advance(db, first, "noted", "rejected", T0 + 1)
    same = dict(kind="atomic", source="retry", environment="files", env_class=kit.CLASS, effect_class=kit.EFFECT,
                shape={})
    held = growth.note(db, **same, evidence=[("episode", kit.episode_id(1))], counts={"files_create": 2}, now=T0 + 2)
    assert held == (first, False) and growth.get(db, first)["hold"] == "suppressed"
    grown = growth.note(db, **same, evidence=[("episode", kit.episode_id(1)), ("episode", kit.episode_id(2))],
                        now=T0 + 3)
    assert grown.new and grown.id != first


def test_what_joined_an_open_opportunity_was_turned_down_with_it(db):
    first = noted(db, 1)
    same = dict(kind="atomic", source="retry", environment="files", env_class=kit.CLASS, effect_class=kit.EFFECT,
                shape={})
    one, two = [("episode", kit.episode_id(1))], [("episode", kit.episode_id(2))]
    assert growth.note(db, **same, evidence=two, now=T0 + 1) == (first, False)
    growth.advance(db, first, "noted", "rejected", T0 + 2)
    for seen in (one, two, two + one):
        assert growth.note(db, **same, evidence=seen, now=T0 + 3) == (first, False)
    assert growth.get(db, first)["hold"] == "suppressed"
    again = growth.note(db, **same, evidence=one, counts={"files_create": 9}, now=T0 + 4)
    assert again.new                                            # (seen more often than before)
    assert growth.note(db, **same, evidence=one, counts={"files_create": 10}, now=T0 + 5) == (again.id, False)
    growth.advance(db, again.id, "noted", "rejected", T0 + 6)
    assert growth.note(db, **same, evidence=one, counts={"files_create": 10}, now=T0 + 7) == (again.id, False)


def test_one_change_of_method_is_looked_at_at_a_time(db):
    first = noted(db, 1, kind="method")
    other = growth.note(db, kind="method", source="method", environment="web", env_class="f" * 16,
                        effect_class="f" * 16, shape={}, evidence=[("episode", kit.episode_id(2))], now=T0)
    assert other == (first, False)
    assert growth.refs(db, "opportunity", first) == [("evidence", "episode", kit.episode_id(1))]
    assert noted(db, 1, effect_class="f" * 16) != first        # (another kind is not held back by it)


@pytest.mark.parametrize("change", [
    {"evidence": []}, {"kind": "dream"}, {"source": "whim"}, {"depth": 3}, {"depth": True},
    {"shape": {"name": "My tax folder"}}, {"shape": {"My Key": 1}}, {"shape": {"n": float("nan")}}, {"shape": {"n": None}},
])
def test_an_opportunity_holds_figures_fixed_words_and_references_only(db, change):
    values = dict(kind="atomic", source="retry", environment="files", env_class=kit.CLASS, effect_class=kit.EFFECT,
                  shape={}, evidence=[("episode", kit.episode_id(1))], now=T0) | change
    with pytest.raises((ValidationError, sqlite3.IntegrityError)):
        growth.note(db, **values)
    assert kit.rows(db, "growth_opportunities") == [] and kit.rows(db, "growth_refs") == []


def test_a_json_value_may_name_a_record_by_its_random_id_and_no_task_or_text(db):
    oid = noted(db, 1)
    growth.update(db, oid, T0, contract={"skill": "skill:" + kit.skill_id(1), "ok": True, "share": 0.5})
    for bad in ({"task": "task:" + kit.task_id(1)}, {"knowledge": "knowledge:7"}, {"said": "put it away"}):
        with pytest.raises(sqlite3.IntegrityError):
            growth.update(db, oid, T0, contract=bad)


def test_a_reference_is_typed_and_written_once(db):
    oid = noted(db, 1)
    growth.add_ref(db, "opportunity", oid, "subject", "skill", kit.skill_id(1))
    growth.add_ref(db, "opportunity", oid, "subject", "skill", kit.skill_id(1))
    assert growth.refs(db, "opportunity", oid, "subject") == [("subject", "skill", kit.skill_id(1))]
    for bad in (("opportunity", oid, "subject", "skill", "rename my notes"), ("opportunity", oid, "task", "task", "7"),
                ("opportunity", oid, "claim", "claim", "imagined:" + "0" * 32)):
        with pytest.raises(sqlite3.IntegrityError):
            growth.add_ref(db, *bad)
    for bad in (("person", oid, "subject", "skill", kit.skill_id(1)), ("step", oid, "subject", "skill", kit.skill_id(1)),
                ("opportunity", oid, "because", "skill", kit.skill_id(1))):
        with pytest.raises(ValidationError):
            growth.add_ref(db, *bad)


def test_the_evidence_of_two_projects_and_of_none_makes_three_opportunities(db):
    for n in (3, 4):
        kit.task(db, n)
    kit.tag(db, "Harbour House", 1, 4)
    kit.tag(db, "Allotment", 2)
    ours, theirs, standing = (noted(db, n) for n in (1, 2, 3))              # the same need three times
    held = [growth.get(db, o) for o in (ours, theirs, standing)]
    assert [h["project_digest"] for h in held] == [growth.project_digest(db, "Harbour House"),
                                                   growth.project_digest(db, "allotment"), None]
    assert len({h["digest"] for h in held}) == 3
    same = dict(kind="atomic", source="retry", environment="files", env_class=kit.CLASS, effect_class=kit.EFFECT,
                shape={}, now=T0 + 1)
    assert growth.note(db, **same, evidence=[("episode", kit.episode_id(4))], project="harbour house") == (ours, False)
    assert growth.refs(db, "opportunity", ours) == [("evidence", "episode", kit.episode_id(n)) for n in (1, 4)]
    before = kit.rows(db, "growth_refs")
    for episodes, project in (((1, 2), None), ((1, 3), None), ((2,), "Harbour House"), ((3,), "Allotment"), ((1,), " ")):
        with pytest.raises(ValidationError):
            growth.note(db, **same, evidence=[("episode", kit.episode_id(n)) for n in episodes], project=project)
    assert kit.rows(db, "growth_refs") == before


def test_whose_evidence_is_says_the_owners_tag_and_for_what_has_none_the_caller(db):
    known, claim = kit.knowledge(db, 12), kit.claim(db, 7, 1)
    kit.tag(db, "Harbour House", 1)
    with store.write(db):
        projects.tag(db, "knowledge", known, "allotment")
    skill = [("skill", kit.skill_id(1))]
    for evidence, project, owner in (([("task", kit.task_id(1))], None, "harbour house"),
                                     ([("claim", claim)], None, "harbour house"),
                                     ([("knowledge", str(known))], None, "allotment"),
                                     ([("task", kit.task_id(2))], None, None), (skill, None, None),
                                     (skill, "Allotment", "allotment"),
                                     ([*skill, ("episode", kit.episode_id(1))], None, "harbour house")):
        assert growth.project_of(db, evidence, project) == owner, evidence


def test_a_projects_name_is_held_as_a_salted_digest(db, tmp_path):
    kit.tag(db, "Harbour House", 1)
    oid = noted(db, 1, project="Harbour House")
    digest = growth.get(db, oid)["project_digest"]
    assert len(digest) == 16 and digest == growth.project_digest(db, "Harbour House")
    other = kit.individual(tmp_path / "other.sqlite")
    assert growth.project_digest(other, "Harbour House") != digest
    other.close()
    with pytest.raises(sqlite3.IntegrityError, match="only ever cleared"):
        kit.write(db, "UPDATE growth_opportunities SET project_digest=? WHERE id=?", ("f" * 16, oid))


def test_a_clock_set_back_leaves_no_opportunity_waiting_in_the_future(db):
    oid = noted(db, 1, now=T0 + 50 * DAY)
    growth.update(db, oid, T0 + 50 * DAY, next_at=T0 + 51 * DAY, expires_at=T0 + 80 * DAY)
    assert growth.on_clock_break(db, T0) == 1
    held = growth.get(db, oid)
    assert (held["next_at"], held["expires_at"], held["updated_at"]) == (T0, T0, T0)
    assert growth.on_clock_break(db, T0) == 0


def test_a_write_inside_the_callers_transaction_is_undone_with_it(db):
    db.execute("BEGIN IMMEDIATE")
    oid = noted(db, 1)
    assert db.in_transaction and growth.get(db, oid)
    db.execute("ROLLBACK")
    assert growth.opportunities(db) == []

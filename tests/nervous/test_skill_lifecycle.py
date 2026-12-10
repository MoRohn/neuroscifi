"""The lifecycle of a skill (NERVOUS SPEC 11.4, AMENDMENTS B6, F2; lane N9): the owner adopts an eligible skill with one
`nervous.procedural` ledger row; the validated gate does the same only when the settings say so and only for skills
drawn wholly from home; two live failures in a row, or a low upper bound after five uses, demote the active version
and restore the previous one; the owner demotes, rolls back and retires; the transition table holds in code and in
SQL; a forgotten source task clears the skill and retires it; and `nsf nervous skills|skill|promote|demote|rollback|
retire` say so in plain words."""
import copy
import json
import sqlite3

import pytest

from neuroscifi import cli as nsf
from neuroscifi.instance import store
from neuroscifi.instance.errors import Conflict, ValidationError
from neuroscifi.nervous import config, record, skills, vocab

from nervous_loopkit import call
from nervous_skillkit import Clock, VARIANT, episodes_then_induce, rename, tried_and_settled, world


@pytest.fixture
def place(tmp_path):
    db, path, ws = world(tmp_path)
    yield db, path, ws, Clock()
    db.close()


@pytest.fixture
def eligible(place):
    db, path, ws, clock = place
    out, actions = episodes_then_induce(db, path, ws, clock)
    assert tried_and_settled(db, path, out["skill"], clock)["state"] == "eligible"
    return place, out["skill"], actions


def second_version(db, first, clock):
    """Version 2 of the same lineage (its body differs by one check), eligible."""
    body = copy.deepcopy(record.skill(db, first)["body"])
    body["steps"][0]["expect"] = [p for p in body["steps"][0]["expect"] if p.get("path") != "index.txt"]
    skill_id = skills.propose(db, body, clock())
    record.move_skill(db, skill_id, "proposed", "eligible", "trials_passed", clock())
    return skill_id


def ledger(db):
    return db.execute("SELECT capability, level, change, evidence, decision, decided_by FROM improvement_ledger "
                      "ORDER BY id").fetchall()


def test_owner_adopts_with_ledger_row(eligible):
    (db, _path, _ws, clock), skill_id, _ = eligible
    out = skills.promote(db, skill_id, clock())
    assert out == {"active": skill_id, "superseded": None}
    row = record.skill(db, skill_id)
    assert (row["state"], row["reason"]) == ("active", "owner")
    ((capability, level, change, evidence, decision, by),) = ledger(db)
    assert (capability, level, decision, by) == ("nervous.procedural", 3, "retain", "owner")
    assert change == f"skill {row['lineage']} v 1 for organize in files"
    assert json.loads(evidence) == {"trials": 16, "passed": 16, "lower": row["lower"], "regressions": 0}
    assert row["ledger_id"] is not None
    with pytest.raises(Conflict):
        skills.promote(db, skill_id, clock())                                 # only an eligible skill


def test_validated_promotes_without_owner(eligible):
    (db, _path, _ws, clock), skill_id, _ = eligible
    assert skills.promote_validated(db, clock(), config.NervousConfig()) == []         # the default: the owner
    assert skills.promote_validated(db, clock(), config.NervousConfig(promotion="validated")) == [skill_id]
    row = record.skill(db, skill_id)
    assert (row["state"], row["reason"]) == ("active", "validated")
    assert ledger(db)[-1][4:] == ("retain", "gate")


def test_a_skill_drawn_from_another_device_needs_the_owner(eligible):
    (db, _path, _ws, clock), skill_id, _ = eligible
    body = copy.deepcopy(record.skill(db, skill_id)["body"])
    body["steps"][0]["expect"] = body["steps"][0]["expect"][:2]
    other = skills.propose(db, body, clock(), origin_device="d" * 16)               # F2
    record.move_skill(db, other, "proposed", "eligible", "trials_passed", clock())
    cfg = config.NervousConfig(promotion="validated")
    assert other not in skills.promote_validated(db, clock(), cfg)
    with pytest.raises(Conflict):
        skills.promote(db, other, clock(), by="validated")
    assert skills.promote(db, other, clock(), by="owner")["active"] == other


def test_two_failures_demote_and_restore_previous(eligible):
    (db, path, ws, clock), first, _ = eligible
    skills.promote(db, first, clock())
    second = second_version(db, first, clock)
    assert skills.promote(db, second, clock())["superseded"] == first
    # two real reflex uses of the active version end unverified: the destination is already taken (the place keeps
    # its class: files only, two to four of them)
    for src in ("memo.txt", "plan.txt"):
        _t, action, _gw = rename(db, path, ws, src, "letter.txt", clock=clock,
                                 layout={"index.txt": "x\n", "letter.txt": "taken\n"},
                                 turns=[[call("finish", summary="no")]])
        assert record.episode(db, action["episode"])["skill_id"] == second
    row = record.skill(db, second)
    assert (row["state"], row["reason"], row["live_failed"], row["live_streak_failed"]) == \
        ("rolled_back", "live_failure", 2, 2)
    back = record.skill(db, first)
    assert (back["state"], back["reason"]) == ("active", "restored_by_rollback")
    assert ledger(db)[-1][4:] == ("revert", "gate")


def test_the_upper_bound_rule_demotes_after_five_uses(eligible):
    (db, _path, _ws, clock), skill_id, _ = eligible
    skills.promote(db, skill_id, clock())
    cfg = config.NervousConfig()
    outcomes = [True, False, True, False, False]       # never two failures in a row until the fifth use
    for passed in outcomes[:4]:
        assert skills.record_use(db, skill_id, passed, clock(), cfg)["demoted"] is False
    out = skills.record_use(db, skill_id, False, clock(), cfg)
    assert out == {"demoted": True, "restored": None}  # 2 of 5: an upper bound of 0.77 < 0.80 (and a streak of 2)
    row = record.skill(db, skill_id)
    assert (row["state"], row["reason"], row["live_passed"], row["live_failed"]) == \
        ("rolled_back", "live_failure", 2, 3)
    other = second_version(db, skill_id, clock)
    skills.promote(db, other, clock())
    for passed in (True, True, False, True, True, True, False):
        skills.record_use(db, other, passed, clock(), cfg)                         # 5 of 7, no streak of two
    assert record.skill(db, other)["state"] == "active"


def test_owner_rollback_demote_and_retire(eligible):
    (db, _path, _ws, clock), first, _ = eligible
    skills.promote(db, first, clock())
    second = second_version(db, first, clock)
    skills.promote(db, second, clock())
    assert skills.rollback(db, second, clock()) == {"rolled_back": second, "restored": first}
    assert (record.skill(db, second)["state"], record.skill(db, second)["reason"]) == ("rolled_back", "owner")
    assert record.skill(db, first)["state"] == "active"
    assert skills.demote(db, first, clock()) == {"rolled_back": first, "restored": None}
    assert record.skill(db, first)["state"] == "rolled_back"
    with pytest.raises(Conflict):
        skills.retire(db, first, clock())                                           # rolled back: nothing to retire
    body = copy.deepcopy(record.skill(db, first)["body"])
    body["post"] = body["post"][:1]
    fresh = skills.propose(db, body, clock())
    assert skills.retire(db, fresh, clock()) == {"retired": fresh}
    assert (record.skill(db, fresh)["state"], record.skill(db, fresh)["reason"]) == ("retired", "owner")


def test_transitions_outside_table_refused_by_sql_and_code(eligible):
    (db, _path, _ws, clock), skill_id, _ = eligible
    with pytest.raises(ValidationError):
        record.move_skill(db, skill_id, "eligible", "superseded", "superseded_by_version", clock())
    with pytest.raises(sqlite3.IntegrityError):
        with store.write(db):
            db.execute("UPDATE nervous_skills SET state='active', reason='trials_passed' WHERE id=?", (skill_id,))
    with pytest.raises(sqlite3.IntegrityError):
        with store.write(db):
            db.execute("UPDATE nervous_skills SET state='superseded', reason='superseded_by_version' WHERE id=?",
                       (skill_id,))
    allowed = {(a, b) for a, b, _r in vocab.SKILL_TRANSITIONS}
    assert ("eligible", "active") in allowed and ("eligible", "superseded") not in allowed
    assert record.skill(db, skill_id)["state"] == "eligible"


def test_a_forgotten_source_task_retires_the_skill_and_clears_it(eligible):
    (db, path, _ws, clock), skill_id, actions = eligible
    skills.promote(db, skill_id, clock())
    from neuroscifi.instance import governance
    source = record.episode(db, record.skill(db, skill_id)["body"]["sources"][0])
    governance.forget_research(db, source["task_id"], clock())
    row = record.skill(db, skill_id)
    assert (row["state"], row["reason"], row["body"]) == ("retired", "source_forgotten", None)
    assert record.trials(db, skill_id) == []
    assert source["id"] not in record.skill_sources(db, skill_id)
    code, out = nsf_run(path, "skill", skill_id)
    assert code == 0 and "cleared when a task it was drawn from was forgotten" in out


def nsf_run(path, *words, json_out=False):
    import contextlib
    import io
    buffer, errors = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(buffer), contextlib.redirect_stderr(errors):
        code = nsf.main(["nervous", *words, "--db", str(path), *(["--json"] if json_out else [])])
    text = buffer.getvalue() if code == 0 else errors.getvalue()
    return code, (json.loads(text) if json_out and code == 0 else text)


def test_the_owner_commands(eligible):
    (db, path, ws, clock), skill_id, _ = eligible
    db.commit()
    code, out = nsf_run(path, "skills")
    assert code == 0 and "Skills learned on your machine" in out and skill_id in out
    assert "passed its trials; adopt it with: nsf nervous promote " + skill_id in out
    assert "Trials: 16 of 16 passed" in out
    code, out = nsf_run(path, "skill", skill_id)
    assert code == 0 and "1. organize: move the file named '{p1}' (cli move_path, lasting changes)" in out
    assert "p1 (path): the plan's 'path' of intention 0." in out and "Drawn from 2 tasks" in out
    code, out = nsf_run(path, "promote", skill_id)
    assert code == 0 and f"Skill {skill_id} is now in use (version 1)." in out
    code, err = nsf_run(path, "promote", skill_id)
    assert code == 2 and "not eligible" in err
    rename(db, path, ws, "memo.txt", "letter.txt", clock=clock, turns=[])
    db.commit()
    code, value = nsf_run(path, "skill", skill_id, json_out=True)
    assert code == 0 and value["uses"]["count"] == 1 and value["uses"]["model_calls"] == 1
    assert value["sources"]["count"] == 2 and value["skill"]["live_passed"] == 1
    code, out = nsf_run(path, "skill", skill_id)
    assert "Measured on its uses (1): 1.0 calls to the model" in out
    for word in ("better", "improv", "faster", "saved"):
        assert word not in out.lower()
    code, out = nsf_run(path, "rollback", skill_id)
    assert code == 0 and "There is no earlier version to return to." in out
    code, err = nsf_run(path, "demote", skill_id)
    assert code == 2 and "not active" in err
    code, err = nsf_run(path, "retire", "nk_nothing")
    assert code == 2
    code, value = nsf_run(path, "skills", json_out=True)
    assert [s["state"] for s in value["skills"]] == ["rolled_back"] and "body" not in value["skills"][0]


def test_reflex_failure_counts_and_streak_resets_on_a_pass(eligible):
    (db, path, ws, clock), skill_id, _ = eligible
    skills.promote(db, skill_id, clock())
    rename(db, path, ws, "memo.txt", "letter.txt", clock=clock, layout=VARIANT, turns=[[call("finish", summary="x")]])
    assert record.skill(db, skill_id)["live_streak_failed"] == 1
    rename(db, path, ws, "plan.txt", "goal.txt", clock=clock, turns=[])
    row = record.skill(db, skill_id)
    assert (row["state"], row["live_passed"], row["live_failed"], row["live_streak_failed"]) == ("active", 1, 1, 0)

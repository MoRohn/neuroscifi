"""The veto foresight puts in skills.matching (PREDICTIVE lane action 7) on a FIXED skill library (one rename skill
induced and promoted the way tests/nervous/test_reflex.py does): with no veto the matcher is the existing one; a
learned exception of the skill in this place holds it back in mode active (the deliberate loop carries the task, a
`defer` decision is recorded); in mode shadow the would-be veto is recorded and the skill runs; an exception under
other cues, or in another place, holds nothing back; a reflex surprise resolves the decision to use the skill as
contradicted, with its cues, and revokes the skill for the episode."""
import pytest

from neuroscifi.foresight import config as fconfig
from neuroscifi.foresight import store as fstore
from neuroscifi.foresight.estimate import Cell
from neuroscifi.nervous import forethought, foresee, record, skills
from neuroscifi.nervous.environments import Environment
from neuroscifi.nervous.levels import cli as cli_level

from nervous_loopkit import call
from nervous_skillkit import (VARIANT, Clock, episodes_then_induce, lay_out, model_steps, plan, rename,
                              tried_and_settled, world)


@pytest.fixture
def promoted(tmp_path):
    db, path, ws = world(tmp_path)
    clock = Clock()
    out, _ = episodes_then_induce(db, path, ws, clock)
    assert tried_and_settled(db, path, out["skill"], clock)["state"] == "eligible"
    skills.promote(db, out["skill"], clock())
    yield db, path, ws, clock, out["skill"]
    db.close()


def _exception(db, ws, skill_id, cues, now):
    scope = fconfig.scope_key(db, "files", str(ws))
    v = fstore.create_version(db, now, decided_by="harness")
    fstore.put_assoc(db, v, scope, "skill_exception",
                     f"{fstore.skill_key(skill_id)}|{cues.text()}", Cell(n=6.0, s=3.0, ss=3.0, hi=3.0, at=now,
                                                                          last_at=now))
    fstore.to_shadow(db, v, now, "harness")
    fstore.adopt(db, v, now, "harness")
    return scope


def _stale(monkeypatch):
    monkeypatch.setattr(forethought.Forethought, "match_cues", lambda self: foresee.cues(stale=True))


def test_no_veto_is_the_existing_matcher(promoted):
    db, path, ws, clock, skill_id = promoted
    lay_out(ws, {"index.txt": "the index\n"}, "memo.txt")
    percept = cli_level.CliProvider({}).perceive(Environment("files", "files:x", "home", "x", root=str(ws)))
    asked = plan("memo.txt", "letter.txt")
    plain = skills.matching(db, "files", percept, asked)
    assert [f[0]["id"] for f in plain] == [skill_id]
    assert skills.matching(db, "files", percept, asked, veto=None) == plain
    assert skills.matching(db, "files", percept, asked, veto=lambda row: False) == plain
    assert skills.matching(db, "files", percept, asked, veto=lambda row: row["id"] == skill_id) == []
    assert skills.applicable(db, "files", percept, asked, veto=lambda row: True) is None


def test_a_learned_exception_holds_the_skill_back_in_mode_active(promoted, monkeypatch):
    db, path, ws, clock, skill_id = promoted
    _exception(db, ws, skill_id, foresee.cues(stale=True), clock())
    fconfig.set_mode(db, "active")
    _stale(monkeypatch)
    _task, action, gateway = rename(db, path, ws, "memo.txt", "letter.txt", clock=clock)
    assert action["outcome"] == "verified" and len(model_steps(gateway)) == 2     # the deliberate loop carried it
    assert record.episode(db, action["episode"])["reflex"] == 0
    (d,) = [d for d in fstore.decisions(db) if d["point"] == "skill_match"]
    assert (d["chosen"], d["context"]["existing"], d["context"]["skill"], d["mode"]) == ("defer", "use_reflex", skill_id,
                                                                             "active")
    assert (d["route"], d["why"][0], d["context"]["reflex_state"]) == ("existing", "reflex_exception",
                                                                        "learned_exception")
    assert d["cues"].words == ("stale",) and (d["resolution"], d["outcome_source"]) == ("supported",
                                                                                         "internal_readback")


def test_shadow_records_the_would_be_veto_and_the_skill_runs(promoted, monkeypatch):
    db, path, ws, clock, skill_id = promoted
    _exception(db, ws, skill_id, foresee.cues(stale=True), clock())
    fconfig.set_mode(db, "shadow")
    _stale(monkeypatch)
    _task, action, gateway = rename(db, path, ws, "memo.txt", "letter.txt", clock=clock, turns=[])
    assert action["outcome"] == "verified" and model_steps(gateway) == []
    assert record.episode(db, action["episode"])["skill_id"] == skill_id
    (d,) = [d for d in fstore.decisions(db) if d["point"] == "skill_match"]
    assert (d["chosen"], d["mode"], d["resolution"], d["outcome_source"]) == ("defer", "shadow", "unknown",
                                                                              "missing")


def test_an_exception_under_other_cues_or_in_another_place_holds_nothing_back(promoted, monkeypatch, tmp_path):
    db, path, ws, clock, skill_id = promoted
    _exception(db, tmp_path / "elsewhere", skill_id, foresee.cues(stale=True), clock())
    _exception(db, ws, skill_id, foresee.cues(contradiction=True), clock())
    fconfig.set_mode(db, "active")
    _stale(monkeypatch)
    _task, action, gateway = rename(db, path, ws, "memo.txt", "letter.txt", clock=clock, turns=[])
    assert action["outcome"] == "verified" and model_steps(gateway) == []
    (d,) = [d for d in fstore.decisions(db) if d["point"] == "skill_match"]
    assert (d["chosen"], d["resolution"]) == ("use_reflex", "supported")


def test_a_reflex_surprise_resolves_the_use_contradicted_and_revokes_the_skill(promoted):
    """An interface change (test_reflex.py's VARIANT): the skill applies, moves the file, and its check of the place
    fails: the reflex stops there (`_fail`)."""
    db, path, ws, clock, skill_id = promoted
    fconfig.set_mode(db, "active")
    _task, action, gateway = rename(db, path, ws, "memo.txt", "letter.txt", clock=clock, layout=VARIANT,
                                    turns=[lambda messages: [call("finish", summary="moved")]])
    assert record.episode(db, action["episode"])["reflex"] == 1 and model_steps(gateway)
    (d,) = [d for d in fstore.decisions(db) if d["point"] == "skill_match"]
    assert (d["chosen"], d["context"]["skill"], d["resolution"], d["outcome_source"], d["attribution"]) == (
        "use_reflex", skill_id, "contradicted", "internal_readback", "action_failure")
    assert all(d["resolved_at"] is not None for d in fstore.decisions(db))

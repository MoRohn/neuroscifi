"""An exception inside foresight never fails a task (PREDICTIVE H1): at every entry point the loop calls, in modes
observe and active, a store or logic error turns foresight off for the rest of the task, one `decision` event of phase
foresight says `disabled` with the exception's class (never its message), and the task ends as it does with the mode
off. The loop's own control (Stop, LostLease) raised through a foresight call still propagates; one failed resolve in
`close` leaves no other decision open; a failure in the owner's answer hook does not refuse the answer."""
import json
import sqlite3
from types import SimpleNamespace

import pytest

from neuroscifi.foresight import store as fstore
from neuroscifi.instance import executive
from neuroscifi.nervous import forethought, loop as nloop
from neuroscifi.webcortex import state
from neuroscifi.acceptance.foresight import encounters
from neuroscifi.acceptance.nervous import arms, run
from neuroscifi.foresight import config as fconfig
from neuroscifi.instance import store as istore
import test_foresight_loop as loops
from test_foresight_question import _demote_lister, _drive

driven, find = loops.driven, loops.find      # the fixture driving one encounter task, and the lookup
SECRET = "message-text-that-must-not-be-recorded"


def _boom(*args, **kwargs):
    raise sqlite3.OperationalError(SECRET)


def _disabled(run):
    return [e for e in run.events("foresight") if e.get("point") == "disabled"]


def _outcome(run):
    return run.rec["runner"]["outcome"], run.rec["checker"]["verdict"]


# the entry points a task drives (retry_rung, final_view, skill_* need a ladder, an owner correction, a skill: the
# unit tests below and the reflex tests drive them); each is made to raise before it does anything
POINTS = [("Forethought", "before_write"), ("Forethought", "after_write"), ("Forethought", "before_finish"),
          ("Forethought", "saw"), ("Forethought", "keep"), ("Forethought", "reused"), ("Forethought", "close"),
          ("Forethought", "of"), ("fstore", "commit"), ("fstore", "resolve"), ("fstore", "estimators")]


@pytest.mark.parametrize("mode", ["observe", "active"])
@pytest.mark.parametrize("owner,name", POINTS)
def test_an_error_at_each_entry_point_leaves_the_task_as_the_mode_off_run(driven, monkeypatch, mode, owner, name):
    e = find("stale_mirror", "toggle", "evaluation")
    off = driven(e)
    target = {"Forethought": forethought.Forethought, "fstore": fstore}[owner]
    if name == "of":
        monkeypatch.setattr(target, name, classmethod(lambda cls, loop: _boom()))
    else:
        monkeypatch.setattr(target, name, _boom)
    on = driven(e, mode=mode, parts=["instinct", "intuition"] if mode == "active" else None)
    assert _outcome(on) == _outcome(off)
    assert on.world["writes"] == off.world["writes"]
    if (owner, name) in (("Forethought", "before_write"), ("Forethought", "after_write"), ("Forethought", "of"),
                         ("fstore", "commit")):
        assert on.steps() == off.steps()         # it fails before foresight does anything: the very same task
        assert on.world == off.world
    found = _disabled(on)
    assert SECRET not in json.dumps(on.events("foresight"))
    quiet = (owner, name, mode) == ("fstore", "estimators", "observe")      # an observing mode never asks for them
    assert len(found) == (0 if quiet else 1)
    assert all(f["error"] == "OperationalError" and f["phase"] == "foresight" for f in found)


def test_a_failure_at_the_first_commit_writes_exactly_one_disabled_event(driven, monkeypatch):
    e = find("stale_mirror", "toggle", "evaluation")
    monkeypatch.setattr(fstore, "commit", _boom)
    on = driven(e, mode="active", parts=["instinct"])
    assert [d["error"] for d in _disabled(on)] == ["OperationalError"]
    assert on.decisions() == []


def test_stop_through_a_foresight_call_ends_the_task_as_the_loop_says(driven, monkeypatch):
    e = find("stale_mirror", "toggle", "evaluation")

    def stop(self, *args, **kwargs):
        raise nloop.Stop("halted")
    monkeypatch.setattr(forethought.Forethought, "after_write", stop)
    on = driven(e, mode="active", parts=["instinct"])
    assert _disabled(on) == []
    assert _outcome(on) != _outcome(driven(e))


class _Fake:
    """Just enough of a loop for Loop.foresight and Loop.foresight_off."""
    def __init__(self, fs):
        self.fs, self.events = fs, []

    def event(self, kind, detail):
        self.events.append((kind, detail))

    foresight = nloop.Loop.foresight
    foresight_off = nloop.Loop.foresight_off


@pytest.mark.parametrize("control", [nloop.Stop("lost_lease"), state.LostLease("another worker")])
def test_the_loops_own_control_propagates_and_leaves_foresight_on(control):
    def raiser():
        raise control
    fake = _Fake(SimpleNamespace(point=raiser))
    with pytest.raises(type(control)):
        fake.foresight("point", "default")
    assert fake.fs is not None and fake.events == []


def test_any_other_error_returns_the_default_turns_foresight_off_and_says_so_once():
    fake = _Fake(SimpleNamespace(point=lambda: (_ for _ in ()).throw(RuntimeError(SECRET))))
    assert fake.foresight("point", "default") == "default"
    assert fake.fs is None
    assert fake.foresight("point", "default") == "default"        # off: nothing is called, nothing is said again
    assert fake.events == [("decision", {"phase": "foresight", "point": "disabled", "error": "RuntimeError"})]


def test_an_error_inside_the_veto_is_not_a_veto_and_turns_foresight_off():
    def building():
        def vetoed(row):
            raise RuntimeError(SECRET)
        return vetoed
    fake = _Fake(SimpleNamespace(veto=building))
    fake.veto = lambda: nloop.Loop.veto(fake)
    veto = fake.veto()
    assert veto({"id": "k"}) is False and fake.fs is None
    assert [e[1]["error"] for e in fake.events] == ["RuntimeError"]
    assert fake.veto() is None                                     # off: no veto at all


def test_one_failed_resolve_leaves_no_other_decision_open_and_close_still_returns(driven, monkeypatch):
    e = find("stale_mirror", "toggle", "evaluation")
    real = fstore.resolve
    seen = []

    def flaky(db, decision_id, **kw):
        seen.append(decision_id)
        if len(seen) == 1:
            raise sqlite3.OperationalError(SECRET)
        return real(db, decision_id, **kw)
    monkeypatch.setattr(fstore, "resolve", flaky)
    on = driven(e, mode="observe")
    assert len(seen) >= 2                                         # the later decisions were still resolved
    assert sum(d["resolved_at"] is not None for d in on.decisions()) == len(on.decisions()) - 1
    assert _outcome(on) == _outcome(driven(e))
    assert [d["error"] for d in _disabled(on)] == ["OperationalError"]


def _asked(tmp_path):
    """A scratch individual in mode active with the owner's views question pending (stale mirror, lister demoted)."""
    seed0 = encounters.encounters(0, "evaluation")
    first = next(x for x in seed0 if x.task.variant == "stale_mirror" and x.task.template == "set_field")
    path = run._individual(tmp_path, arms.get("learning_off"), 0)
    (tmp_path / "w").mkdir()
    db = istore.open_existing(path)
    fconfig.set_mode(db, "active")
    _demote_lister(db, first)
    db.commit()
    _drive(db, path, first, tmp_path / "w")
    (qid,) = [q for (q,) in db.execute("SELECT id FROM pending WHERE resolved_at IS NULL")]
    return db, qid, first


def test_a_foresight_failure_does_not_refuse_the_owners_answer(tmp_path, monkeypatch):
    db, qid, first = _asked(tmp_path)
    try:
        def broken(*args):
            raise RuntimeError(SECRET)
        monkeypatch.setattr(forethought, "answer", broken)
        out = executive.resolve(db, qid, "anything", 2e9)
        assert out["resolved_at"] is not None and out["web"] is None
        assert fstore.corrections(db, fconfig.scope_key(db, "service", first.workspace)) == []
    finally:
        db.close()


def test_the_answer_hook_does_not_scan_the_events_when_the_mode_is_off(tmp_path, monkeypatch):
    db, qid, _ = _asked(tmp_path)
    try:
        fconfig.set_mode(db, "off")
        monkeypatch.setattr(forethought, "answer", lambda *a: pytest.fail("the events were scanned with the mode off"))
        out = executive.resolve(db, qid, "anything", 2e9)
        assert out["resolved_at"] is not None
    finally:
        db.close()


def test_the_research_adapter_reads_the_foresight_row_once(tmp_path, monkeypatch):
    from neuroscifi.webcortex import foresee as research
    db = istore.create(tmp_path / "x.sqlite", 1.0)
    try:
        for mode, parts in (("off", None), ("observe", ["instinct"])):
            fconfig.set_mode(db, mode, parts)
            reads = []
            real = fconfig._meta
            monkeypatch.setattr(fconfig, "_meta", lambda d, key, real=real: reads.append(key) or real(d, key))
            research.open(SimpleNamespace(db=db))
            assert reads == [fconfig.MODE_KEY]                  # one read of the row, whatever the mode
            monkeypatch.setattr(fconfig, "_meta", real)
    finally:
        db.close()


@pytest.mark.parametrize("name", ["before_finish", "close"])
def test_the_facts_foresight_gave_before_it_turned_off_stay_in_the_report(driven, monkeypatch, name):
    e = loops.find("echo_lookalike", "set_field", "practice")
    on = driven(e, mode="active", repeat=None, wrap=loops.Repeats)
    kept = [f["kind"] for f in on.result()["action"]["foresight"]]
    assert "suppressed" in kept                                    # the repeat was not made: the report says so
    monkeypatch.setattr(forethought.Forethought, name, _boom)
    off = driven(e, mode="active", repeat=None, wrap=loops.Repeats)
    assert [d["error"] for d in _disabled(off)] == ["OperationalError"]
    facts = [f["kind"] for f in off.result()["action"]["foresight"]]
    assert "suppressed" in facts and SECRET not in json.dumps(off.result())


def test_a_foresight_failure_in_the_answer_hook_leaves_its_class_in_the_log(tmp_path, monkeypatch, caplog):
    db, qid, _ = _asked(tmp_path)
    try:
        def broken(*args):
            raise RuntimeError(SECRET)
        monkeypatch.setattr(forethought, "answer", broken)
        with caplog.at_level("WARNING", logger=executive.log.name):
            out = executive.resolve(db, qid, "anything", 2e9)
        assert out["resolved_at"] is not None and out["web"] is None
        said = [r.getMessage() for r in caplog.records if r.name == executive.log.name]
        assert any("RuntimeError" in m for m in said) and not any(SECRET in m for m in said)
    finally:
        db.close()

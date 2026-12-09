"""learning/trace.py, spec 18 (RECURSIVE R2-C and its review fixes): when a change the owner confirmed makes an act's
scope `wrong`. Each case is built by hand: readings, an act's trace, and the owner's answer through executive.resolve
(learning_gapkit.Kit), so that the settlement runs where the product runs it. The mechanism is told by two reference
roots before every act. A judgement that cannot change is stored on the scope (judged_change, judgement) and never made
again: expiry cannot change it, and nothing is recomputed for it."""
import json

import pytest

from learning_gapkit import CAMERA, EPOCH, OTHER, T0, Kit
from neuroscifi.instance import beliefs, governance, store
from neuroscifi.learning import cli as learning_cli
from neuroscifi.learning import config, diagnose, estimate, record, trace

SCOPE = "camera:" + CAMERA
DAY = 86_400.0
NONE = dict.fromkeys(trace.REFUSALS, 0)


def kit_of(tmp_path, name="individual.sqlite", **settings):
    kit = Kit(tmp_path, mode="observe", name=name)
    if settings:
        config.save(kit.db, config.LearningConfig(mode="observe", **settings), T0, by="harness")
    return kit


def read(kit, channel, root, value, n, at):
    """n readings recorded at `at`, `at` + 1, ...; returns the last seq."""
    seq = None
    for i in range(n):
        seq = kit.read(channel, root, value, at=at + i)
    return seq


def told(kit, camera=0):
    """The mechanism reads 0 from two reference roots (#1 to #8), the camera `camera` (#9 to #14)."""
    read(kit, "reference", "ref-1", 0, 4, T0 + 1)
    read(kit, "reference", "ref-2", 0, 4, T0 + 5)
    read(kit, "camera", CAMERA, camera, 6, T0 + 9)


def outcome(kit, tid, scope=SCOPE):
    return kit.db.execute("SELECT outcome, outcome_source FROM learning_trace_scopes WHERE trace_id=? AND "
                          "scope_digest=?", (tid, kit.digest(EPOCH, scope))).fetchone()


def judged(kit, tid, scope=SCOPE):
    return kit.db.execute("SELECT judged_change, judgement FROM learning_trace_scopes WHERE trace_id=? AND "
                          "scope_digest=?", (tid, kit.digest(EPOCH, scope))).fetchone()


def settle(kit, now):
    with store.write(kit.db):
        return trace.settle(kit.db, EPOCH, now, at_decision=True)


def scope_rows(kit):
    return kit.db.execute("SELECT * FROM learning_trace_scopes ORDER BY rowid").fetchall()


def turned(kit, old=0):
    """Case (b): the camera reads `old` (#9 to #14), then turns at #15. The act at #17 still held the old relation
    (three readings of the new one against six); the act at #25 had adapted (eleven against six)."""
    told(kit, old)
    read(kit, "camera", CAMERA, 1 - old, 3, T0 + 15)
    first = kit.act(T0 + 100)
    read(kit, "camera", CAMERA, 1 - old, 8, T0 + 110)
    second = kit.act(T0 + 150)
    return first, second


# ---- 18.1: camera and word ------------------------------------------------------------------------------------------

def test_one_reading_between_the_change_s_start_and_the_act_gives_no_outcome(tmp_path):
    """Case (a): the change test's start (#15) is one reading before the act's horizon. Judged once, stored."""
    kit = kit_of(tmp_path)
    told(kit)
    read(kit, "camera", CAMERA, 1, 1, T0 + 15)
    tid = kit.act(T0 + 100)
    read(kit, "camera", CAMERA, 1, 6, T0 + 200)
    change = kit.answer(SCOPE, T0 + 500, confirm=True, since=15)
    assert outcome(kit, tid) == (None, None)
    assert judged(kit, tid) == (change["id"], "too_few_readings")
    assert settle(kit, T0 + 600)["refused"] == NONE                  # stored: not judged or counted again


@pytest.mark.parametrize("old", [0, 1])
def test_an_act_that_held_the_new_relation_gets_no_outcome_and_its_neighbour_that_held_the_old_one_is_wrong(
        tmp_path, monkeypatch, old):
    """Case (b), in both directions of the camera's turn: one recompute of the relation after the change (both acts'
    readings end at the same bound) and one of each act's held relation; the next settlement recomputes nothing."""
    kit = kit_of(tmp_path)
    first, second = turned(kit, old)
    assert trace._acted_bit(kit.db, EPOCH, 17, T0 + 100, SCOPE) == old
    assert trace._acted_bit(kit.db, EPOCH, 25, T0 + 150, SCOPE) == 1 - old
    cid = kit.change(SCOPE, 15, T0 + 500)
    calls = []
    real = trace._undone
    monkeypatch.setattr(trace, "_undone", lambda *a: calls.append(1) or real(*a))
    assert settle(kit, T0 + 500)["refused"] == NONE | {"held_new_relation": 1}
    assert len(calls) == 3
    assert outcome(kit, first) == ("wrong", "owner") and judged(kit, first) == (cid, None)
    assert outcome(kit, second) == (None, None) and judged(kit, second) == (cid, "held_new_relation")
    before, calls[:] = scope_rows(kit), []
    assert settle(kit, T0 + 600)["refused"] == NONE
    assert scope_rows(kit) == before and calls == []


@pytest.mark.parametrize("old", [0, 1])
def test_a_judgement_is_final_and_expiry_does_not_change_it(tmp_path, old):
    """Review fix 1: judged at the answer, then every reading expires (governance.sweep 8 days later: consolidated,
    with no time they were recorded) and the settlement runs again: nothing changes, in both directions of the
    turn."""
    kit = kit_of(tmp_path)
    first, second = turned(kit, old)
    kit.answer(SCOPE, T0 + 500, confirm=True, since=15)
    before = scope_rows(kit)
    assert outcome(kit, first) == ("wrong", "owner") and outcome(kit, second) == (None, None)
    assert governance.sweep(kit.db, T0 + 500 + 8 * DAY)["consolidated"] == 25
    assert kit.db.execute("SELECT count(*) FROM evidence").fetchone() == (0,)
    settle(kit, T0 + 500 + 8 * DAY)
    settle(kit, T0 + 500 + 9 * DAY)
    assert scope_rows(kit) == before


def test_a_first_judgement_after_the_readings_expired_is_evidence_expired_where_it_cannot_be_told(tmp_path):
    """The change is recorded but not judged (no settlement ran) before the readings expire. The act at #17: readings
    after its horizon were consolidated after the confirmation, so whether they came before it cannot be told: no
    outcome, `evidence_expired`. The act at #25: every reading it needs lies at or before its horizon: judged."""
    kit = kit_of(tmp_path)
    first, second = turned(kit)
    cid = kit.change(SCOPE, 15, T0 + 500)
    governance.sweep(kit.db, T0 + 500 + 8 * DAY)
    out = settle(kit, T0 + 500 + 8 * DAY)
    assert out["refused"] == NONE | {"evidence_expired": 1, "held_new_relation": 1}
    assert (outcome(kit, first), judged(kit, first)) == ((None, None), (cid, "evidence_expired"))
    assert judged(kit, second) == (cid, "held_new_relation")


def test_the_bound_never_falls_below_the_act_s_horizon_and_ends_before_the_first_raw_reading_after(tmp_path):
    """_after_bound on the evidence as it stands: the last reading recorded by the confirmation (#5; #6 was recorded
    after it), never below the act's horizon."""
    kit = kit_of(tmp_path)
    read(kit, "camera", CAMERA, 0, 5, T0 + 1)
    read(kit, "camera", CAMERA, 1, 5, T0 + 100)
    change = (kit.change(SCOPE, 3, T0 + 50), SCOPE, 3, T0 + 50)
    assert trace._after_bound(kit.db, EPOCH, change, 4) == 5
    assert trace._after_bound(kit.db, EPOCH, change, 7) == 7


def test_a_later_change_of_another_camera_does_not_bound_the_relation_after_a_change(tmp_path):
    """Review fix 6: a confirmed change starting after the act's horizon cuts the readings only when it is of the same
    scope or of the mechanism."""
    kit = kit_of(tmp_path)
    told(kit)
    read(kit, "camera", OTHER, 0, 4, T0 + 15)
    read(kit, "camera", CAMERA, 1, 6, T0 + 19)
    for scope, since, at in (("camera:" + OTHER, 22, T0 + 40), (SCOPE, 12, T0 + 60)):
        kit.change(scope, since, at)
    change = kit.db.execute("SELECT id, scope, since_seq, created_at FROM changepoints WHERE scope=?",
                            (SCOPE,)).fetchone()
    assert trace._after_bound(kit.db, EPOCH, change, 18) == 24
    kit.change(SCOPE, 22, T0 + 50)
    assert trace._after_bound(kit.db, EPOCH, change, 18) == 21
    kit.change("mechanism", 20, T0 + 55)
    assert trace._after_bound(kit.db, EPOCH, change, 18) == 19


def test_an_evenly_split_segment_after_the_change_decides_nothing(tmp_path):
    """Review fix 5: after the change at #15 the camera read 1 three times and 0 three times: relation_undecided."""
    kit = kit_of(tmp_path)
    told(kit)
    read(kit, "camera", CAMERA, 1, 3, T0 + 15)
    tid = kit.act(T0 + 100)
    read(kit, "camera", CAMERA, 0, 3, T0 + 200)
    change = kit.answer(SCOPE, T0 + 500, confirm=True, since=15)
    assert outcome(kit, tid) == (None, None)
    assert judged(kit, tid) == (change["id"], "relation_undecided")


def test_the_harness_may_lower_wrong_min_readings(tmp_path):
    """With wrong_min_readings 1, case (a)'s act is wrong: the setting is the one the settlement reads."""
    kit = kit_of(tmp_path, wrong_min_readings=1)
    told(kit)
    read(kit, "camera", CAMERA, 1, 1, T0 + 15)
    tid = kit.act(T0 + 100)
    read(kit, "camera", CAMERA, 1, 6, T0 + 200)
    kit.answer(SCOPE, T0 + 500, confirm=True, since=15)
    assert outcome(kit, tid) == ("wrong", "owner")


# ---- the window, a later confirmation, order ------------------------------------------------------------------------

def _refused_with_a_full_window(tmp_path, name="individual.sqlite"):
    """Case (a), then twelve more readings of the camera: the window would close."""
    kit = kit_of(tmp_path, name=name)
    told(kit)
    read(kit, "camera", CAMERA, 1, 1, T0 + 15)
    tid = kit.act(T0 + 100)
    read(kit, "camera", CAMERA, 1, 6, T0 + 200)
    kit.answer(SCOPE, T0 + 500, confirm=True, since=15)
    read(kit, "camera", CAMERA, 1, trace.SETTLE_WINDOW, T0 + 600)
    return kit, tid


def test_the_window_does_not_call_a_refused_scope_unrefuted(tmp_path):
    kit, tid = _refused_with_a_full_window(tmp_path)
    assert trace.executive._new_events(kit.db, EPOCH, SCOPE, 15) >= trace.SETTLE_WINDOW
    settle(kit, T0 + 700)
    assert outcome(kit, tid) == (None, None)
    assert kit.db.execute("SELECT settled_at FROM learning_traces WHERE id=?", (tid,)).fetchone() == (None,)
    settle(kit, T0 + 700 + 30 * DAY)                       # no final_at: a scope with no outcome is never final
    assert kit.db.execute("SELECT outcome, final_at FROM learning_trace_scopes WHERE trace_id=?",
                          (tid,)).fetchone() == (None, None)


def test_a_later_confirmation_of_the_same_scope_labels_an_act_the_first_one_refused_and_diagnose_reads_it(tmp_path):
    """The owner confirms a second change, starting at #13 (three readings to the act's horizon): wrong; and the
    diagnosis rests on that second change, not on the first one confirmed after the act (review fix 3)."""
    kit, tid = _refused_with_a_full_window(tmp_path)
    settle(kit, T0 + 700)
    first = judged(kit, tid)[0]
    second = kit.answer(SCOPE, T0 + 800, confirm=True, since=13)["id"]
    assert outcome(kit, tid) == ("wrong", "owner") and judged(kit, tid) == (second, None)
    wrong = [o for o in estimate.outcomes(kit.db) if o.outcome == "wrong"]
    refs = diagnose.diagnose(kit.db, wrong)["refs"]
    assert ("changepoint", second) in refs and ("changepoint", first) not in refs
    with store.write(kit.db):                                  # without the stored judgement: by the settling time
        kit.db.execute("UPDATE learning_trace_scopes SET judged_change=NULL WHERE trace_id=?", (tid,))
    refs = diagnose.diagnose(kit.db, wrong)["refs"]
    assert ("changepoint", second) in refs and ("changepoint", first) not in refs


def test_the_outcome_does_not_depend_on_which_came_first(tmp_path, monkeypatch):
    """The readings that close the window before the confirmation, or after it; the window's pass alone before the
    confirmation's pass: the act that held the old relation is wrong, the refused one has no outcome, every time.
    (The one dependence on timing: test_an_unrefuted_written_before_the_confirmation_existed_stays_...)"""
    results = []
    for order in ("readings_first", "answer_first", "window_pass_first"):
        kit = kit_of(tmp_path, name=f"{order}.sqlite")
        old, new = turned(kit)
        if order == "answer_first":
            kit.answer(SCOPE, T0 + 500, confirm=True, since=15)
            read(kit, "camera", CAMERA, 1, trace.SETTLE_WINDOW, T0 + 600)
        else:
            read(kit, "camera", CAMERA, 1, trace.SETTLE_WINDOW, T0 + 300)
            if order == "window_pass_first":
                kit.change(SCOPE, 15, T0 + 500)
                with monkeypatch.context() as patched, store.write(kit.db):
                    patched.setattr(trace, "_owner_wrong", lambda *a: None)
                    trace.settle(kit.db, EPOCH, T0 + 600, at_decision=True)         # the window's pass alone
                assert outcome(kit, old) == outcome(kit, new) == (None, None)
            else:
                kit.answer(SCOPE, T0 + 500, confirm=True, since=15)
        settle(kit, T0 + 700)
        results.append((outcome(kit, old), outcome(kit, new)))
    assert results == [(("wrong", "owner"), (None, None))] * 3


def test_an_unrefuted_written_before_the_confirmation_existed_stays_when_the_confirmation_is_refused(tmp_path):
    """The one dependence on timing (review fix 8): the schema permits no move back to no outcome, so an `unrefuted`
    the window wrote before the owner answered stays `unrefuted` (provisional, and final in its time) when the
    confirmation is refused; had the confirmation come first, the act would have no outcome."""
    kit = kit_of(tmp_path)
    told(kit)
    read(kit, "camera", CAMERA, 1, 1, T0 + 15)
    tid = kit.act(T0 + 100)
    read(kit, "camera", CAMERA, 1, trace.SETTLE_WINDOW, T0 + 200)
    settle(kit, T0 + 300)
    assert outcome(kit, tid) == ("unrefuted", "window")
    change = kit.answer(SCOPE, T0 + 500, confirm=True, since=15)
    assert outcome(kit, tid) == ("unrefuted", "window")
    assert judged(kit, tid) == (change["id"], "too_few_readings")


# ---- 18.2: the mechanism --------------------------------------------------------------------------------------------

def _mechanism(tmp_path, after, **settings):
    """The camera reads 0 (#1 to #3), the reference roots say the mechanism is 0 (#4 to #11), then the mechanism turns
    and the camera reads 1 (#12 to #14, three readings); the act at #14 held mechanism 0. `after` puts the readings
    after the act; the owner then confirms a mechanism change since #12."""
    kit = kit_of(tmp_path, **settings)
    read(kit, "camera", CAMERA, 0, 3, T0 + 1)
    read(kit, "reference", "ref-1", 0, 4, T0 + 4)
    read(kit, "reference", "ref-2", 0, 4, T0 + 8)
    read(kit, "camera", CAMERA, 1, 3, T0 + 12)
    tid = kit.act(T0 + 100, scope="mechanism", stratum="d.mechanism")
    assert trace._acted_bit(kit.db, EPOCH, 14, T0 + 100) == 0
    after(kit)
    before = kit.db.execute("SELECT * FROM evidence ORDER BY rowid").fetchall()
    kit.answer("mechanism", T0 + 500, confirm=True, since=12)
    assert kit.db.execute("SELECT * FROM evidence ORDER BY rowid").fetchall() == before
    return kit, tid


def corroborating(kit):
    """Both reference roots say the mechanism turned, right after the act."""
    read(kit, "reference", "ref-1", 1, 3, T0 + 200)
    read(kit, "reference", "ref-2", 1, 3, T0 + 210)


def late(kit):
    """Twelve camera readings first (the window's readings hold no reference reading), then the roots say it."""
    read(kit, "camera", CAMERA, 1, 12, T0 + 200)
    read(kit, "reference", "ref-1", 1, 3, T0 + 220)
    read(kit, "reference", "ref-2", 1, 3, T0 + 230)


def few(kit):
    """Four camera readings after the act: no reference reading, and the window not yet full."""
    read(kit, "camera", CAMERA, 1, 4, T0 + 200)


def test_reference_readings_that_corroborate_a_mechanism_change_make_the_act_wrong(tmp_path):
    kit, tid = _mechanism(tmp_path, corroborating)
    assert outcome(kit, tid, "mechanism") == ("wrong", "owner")


def test_without_corroborating_reference_readings_the_mechanism_gets_no_outcome(tmp_path):
    """The window's twelve readings hold no reference reading: final, stored, and the window does not settle it."""
    kit, tid = _mechanism(tmp_path, late)
    assert outcome(kit, tid, "mechanism") == (None, None)
    assert judged(kit, tid, "mechanism")[1] == "not_corroborated"
    assert settle(kit, T0 + 600)["refused"] == NONE
    assert outcome(kit, tid, "mechanism") == (None, None)


def test_not_corroborated_is_judged_again_until_the_window_s_readings_arrived(tmp_path):
    """Four readings after the act: `not_corroborated` can still change, so it is not stored and is judged at each
    settlement; once both roots say it within the window's readings, the act is wrong."""
    kit, tid = _mechanism(tmp_path, few)
    assert outcome(kit, tid, "mechanism") == (None, None) and judged(kit, tid, "mechanism") == (None, None)
    assert settle(kit, T0 + 600)["refused"] == NONE | {"not_corroborated": 1}
    corroborating(kit)
    settle(kit, T0 + 700)
    assert outcome(kit, tid, "mechanism") == ("wrong", "owner")


def test_with_the_corroboration_gate_at_zero_the_owner_s_confirmation_alone_settles_the_mechanism(tmp_path):
    kit, tid = _mechanism(tmp_path, late, mechanism_corroboration=0)
    assert outcome(kit, tid, "mechanism") == ("wrong", "owner")


def test_corroboration_is_strict(tmp_path, monkeypatch):
    """Review fix 4: P(the mechanism differs) must be MORE than the setting; 0 turns the condition off."""
    db = store.create(":memory:", T0)
    monkeypatch.setattr(trace, "_readings_after", lambda *a: [])
    for p_one, held, at_least, expected in ((0.5, 0, 0.5, False), (0.5, 1, 0.5, False), (0.51, 0, 0.5, True),
                                            (0.49, 1, 0.5, True), (0.7, 0, 0.7, False), (None, 0, 0.0, True),
                                            (None, 0, 0.5, False)):
        monkeypatch.setattr(trace, "reference_probability", lambda readings, p=p_one: (p, 2))
        assert trace._corroborated(db, EPOCH, 1, held, at_least) is expected, (p_one, held, at_least)


def test_with_the_gate_at_zero_the_owner_overrides_a_reference_unrefuted(tmp_path):
    """Review fix 7: at the defaults a confirmation never overrides an `unrefuted` that reference readings settled
    (18.2 reads the same readings); with mechanism_corroboration 0 it can. The roots say the old mechanism right after
    the act (reference `unrefuted`); later the camera and both roots read the new one, and the owner confirms it."""
    results = {}
    for gate in (0.5, 0.0):
        kit = kit_of(tmp_path, name=f"gate-{gate}.sqlite", settle_sources="owner+reference",
                     mechanism_corroboration=gate)
        read(kit, "camera", CAMERA, 0, 3, T0 + 1)
        read(kit, "reference", "ref-1", 0, 4, T0 + 4)
        read(kit, "reference", "ref-2", 0, 4, T0 + 8)
        read(kit, "camera", CAMERA, 1, 3, T0 + 12)
        tid = kit.act(T0 + 100, scope="mechanism", stratum="d.mechanism")
        read(kit, "reference", "ref-1", 0, 3, T0 + 200)
        read(kit, "reference", "ref-2", 0, 3, T0 + 210)
        settle(kit, T0 + 300)
        assert outcome(kit, tid, "mechanism") == ("unrefuted", "reference")
        read(kit, "camera", CAMERA, 1, 6, T0 + 400)
        read(kit, "reference", "ref-1", 1, 8, T0 + 410)
        read(kit, "reference", "ref-2", 1, 8, T0 + 420)
        kit.answer("mechanism", T0 + 500, confirm=True, since=12)
        results[gate] = (outcome(kit, tid, "mechanism"), judged(kit, tid, "mechanism")[1])
    assert results == {0.5: (("unrefuted", "reference"), "not_corroborated"), 0.0: (("wrong", "owner"), None)}


def test_the_mechanism_counts_its_camera_and_word_readings_not_the_references(tmp_path):
    kit, _ = _mechanism(tmp_path, corroborating)
    assert trace._readings_between(kit.db, EPOCH, "mechanism", 4, 14) == 3       # #12 to #14; #4 to #11 are references
    assert trace._readings_between(kit.db, EPOCH, "mechanism", 1, 20) == 6
    assert trace._readings_between(kit.db, EPOCH, SCOPE, 1, 20) == 6


def test_the_new_recomputes_leave_evidence_and_changes_as_they_were(tmp_path, monkeypatch):
    """Spec 18.1 ii's recomputes delete readings and changes inside a savepoint and roll them back, also when the
    recompute raises midway (a judgement that can still change is made again, so the fault is met)."""
    kit, tid = _mechanism(tmp_path, few)
    tables = ("evidence", "changepoints", "deletion_log")
    before = {t: kit.db.execute(f"SELECT * FROM {t} ORDER BY rowid").fetchall() for t in tables}
    settle(kit, T0 + 600)
    assert {t: kit.db.execute(f"SELECT * FROM {t} ORDER BY rowid").fetchall() for t in tables} == before

    def fault(*a, **k):
        raise ZeroDivisionError("injected")
    monkeypatch.setattr(trace.beliefs, "_assess", fault)
    with store.write(kit.db):
        with pytest.raises(ZeroDivisionError):
            trace.settle(kit.db, EPOCH, T0 + 700, at_decision=True)
        assert {t: kit.db.execute(f"SELECT * FROM {t} ORDER BY rowid").fetchall() for t in tables} == before


# ---- what is recomputed ---------------------------------------------------------------------------------------------

def test_a_thousand_refused_scopes_are_recomputed_once_and_never_again(tmp_path, monkeypatch):
    """Review fix 2, counted (not timed): 1,000 acts that had adapted. The answer's settlement recomputes the relation
    after the change once (one bound) and each act's held relation once; the next settlement recomputes nothing."""
    kit = kit_of(tmp_path)
    told(kit)
    read(kit, "camera", CAMERA, 1, 11, T0 + 15)
    for i in range(1000):
        kit.act(T0 + 100 + i)
        kit.read("camera", CAMERA, 1, at=T0 + 100.5 + i)
    calls = []
    real = trace._undone
    monkeypatch.setattr(trace, "_undone", lambda *a: calls.append(1) or real(*a))
    kit.answer(SCOPE, T0 + 2000, confirm=True, since=15)
    assert len(calls) == 1 + 1000
    assert kit.db.execute("SELECT count(*) FROM learning_trace_scopes WHERE judgement='held_new_relation'"
                          ).fetchone() == (1000,)
    calls.clear()
    assert settle(kit, T0 + 2100)["refused"] == NONE
    assert calls == []


# ---- the held relation is the beliefs' own ---------------------------------------------------------------------------

def _states():
    """(name, readings) of several states: (channel, root, value, count) in order."""
    return [
        ("told", [("reference", "ref-1", 0, 4), ("reference", "ref-2", 0, 4), ("camera", CAMERA, 0, 6)]),
        ("told the other way", [("reference", "ref-1", 1, 4), ("reference", "ref-2", 1, 4), ("camera", CAMERA, 1, 6)]),
        ("one root", [("reference", "ref-1", 1, 3), ("camera", CAMERA, 0, 5)]),
        ("camera only", [("camera", CAMERA, 1, 7), ("camera", OTHER, 0, 2)]),
        ("mixed", [("reference", "ref-1", 0, 3), ("reference", "ref-2", 1, 3), ("camera", CAMERA, 1, 4),
                   ("camera", CAMERA, 0, 3)]),
    ]


@pytest.mark.parametrize("name, readings", _states())
def test_the_held_relation_trace_recomputes_is_what_the_beliefs_report(tmp_path, name, readings):
    """Review fix 9: on a file holding later readings and a later confirmed change, _acted_bit at an earlier horizon
    equals what beliefs.compute (the mechanism's p_inverted) and beliefs.reading_probability (the camera) report on a
    file that holds only the readings through that horizon."""
    full, alone = kit_of(tmp_path, name="full.sqlite"), kit_of(tmp_path, name="alone.sqlite")
    for kit in (full, alone):
        at = T0 + 1
        for channel, root, value, n in readings:
            read(kit, channel, root, value, n, at)
            at += n
    horizon = full.horizon()
    read(full, "camera", CAMERA, 1, 9, T0 + 200)
    read(full, "reference", "ref-1", 1, 4, T0 + 220)
    full.change("mechanism", horizon + 1, T0 + 300)
    full.change(SCOPE, horizon + 2, T0 + 310)
    expected = 1 if beliefs.compute(alone.db, EPOCH)["mechanism"]["p_inverted"] >= 0.5 else 0
    assert trace._acted_bit(full.db, EPOCH, horizon, T0 + 150) == expected
    camera = 1 if beliefs.reading_probability(alone.db, EPOCH, "camera", CAMERA) >= 0.5 else 0
    assert trace._acted_bit(full.db, EPOCH, horizon, T0 + 150, SCOPE) == camera


# ---- off ------------------------------------------------------------------------------------------------------------

def test_with_learning_off_a_confirmation_settles_nothing(tmp_path):
    kit = Kit(tmp_path, mode="off")
    first, _ = turned(kit)
    kit.answer(SCOPE, T0 + 500, confirm=True, since=15)
    assert outcome(kit, first) == (None, None) and judged(kit, first) == (None, None)


# ---- the settings and the record ------------------------------------------------------------------------------------

def test_the_two_settings_are_optional_validated_and_carried_by_the_cli():
    plain = json.loads(config.dump(config.LearningConfig()))
    assert "wrong_min_readings" not in plain and "mechanism_corroboration" not in plain
    cfg = config.LearningConfig()
    assert (cfg.wrong_min_readings, cfg.mechanism_corroboration) == (config.WRONG_MIN_READINGS,
                                                                     config.MECHANISM_CORROBORATION) == (3, 0.5)
    cfg = config.LearningConfig(mode="observe", wrong_min_readings=5, mechanism_corroboration=0)
    loaded = config.parse(config.dump(cfg))
    assert (loaded.config.wrong_min_readings, loaded.config.mechanism_corroboration, loaded.problem) == (5, 0.0, None)
    carried = learning_cli._replace(cfg, mode="propose")
    assert (carried.mode, carried.wrong_min_readings, carried.mechanism_corroboration) == ("propose", 5, 0.0)
    for value in (0, -1, 1.5, True, "3", None, config.WRONG_MIN_READINGS_MOST + 1):
        with pytest.raises(config.ValidationError, match="bad_wrong_min_readings"):
            config.LearningConfig(wrong_min_readings=value)
    for value in (-0.1, 1.1, float("nan"), float("inf"), "0.5", True, None):
        with pytest.raises(config.ValidationError, match="bad_mechanism_corroboration"):
            config.LearningConfig(mechanism_corroboration=value)
    good = json.loads(config.dump(config.LearningConfig(mode="propose")))
    for bad, word in ((good | {"wrong_min_readings": 0}, "bad_wrong_min_readings"),
                      (good | {"mechanism_corroboration": 2}, "bad_mechanism_corroboration")):
        assert word in config.ERRORS
        loaded = config.parse(json.dumps(bad))
        assert (loaded.config, loaded.problem) == (config.LearningConfig(), word)     # the whole row: the defaults


def test_the_judgement_words_are_closed_and_the_schema_holds_them(tmp_path):
    from neuroscifi.instance import schema
    assert record.JUDGEMENTS == schema.LEARNING_JUDGEMENTS == trace.REFUSALS
    kit = kit_of(tmp_path)
    told(kit)
    tid = kit.act(T0 + 100)
    cid = kit.change(SCOPE, 3, T0 + 200)
    for bad in ("held_new", "ana"):
        with pytest.raises(Exception):
            kit.db.execute("UPDATE learning_trace_scopes SET judged_change=?, judgement=? WHERE trace_id=?",
                           (cid, bad, tid))
    with pytest.raises(Exception):                         # a word needs the change it was judged against
        kit.db.execute("UPDATE learning_trace_scopes SET judgement='too_few_readings' WHERE trace_id=?", (tid,))
    with pytest.raises(trace.record.ValidationError):
        record.judge_scope(kit.db, tid, kit.digest(EPOCH, SCOPE), True, None)
    record.judge_scope(kit.db, tid, kit.digest(EPOCH, SCOPE), cid, "relation_undecided")
    assert judged(kit, tid) == (cid, "relation_undecided")

"""learning/trace.py, spec 18 (RECURSIVE R2-C and its review fixes): when a change the owner confirmed makes an act's
scope `wrong`. Each case is built by hand: readings, an act's trace, and the owner's answer through executive.resolve
(learning_gapkit.Kit), so that the settlement runs where the product runs it; each act stores the relation the beliefs
held at it (act(): trace.held_bit on the beliefs as they stand, as trace.emit does). The mechanism is told by two
reference roots before every act. A judgement is stored on the scope (judged_change, judgement); every word but
`awaiting_references` is final: expiry cannot change it, and nothing is recomputed for it."""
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


def act(kit, at, scope=SCOPE, **over):
    """An act scoring `scope`, storing the relation the beliefs hold for it now (trace.emit's held bit)."""
    assessed = beliefs._assess(kit.db, EPOCH, detect=False, legacy=False)
    return kit.act(at, scope=scope, held=trace.held_bit(assessed, scope), **over)


def held(kit, tid, scope=SCOPE):
    return kit.db.execute("SELECT held FROM learning_trace_scopes WHERE trace_id=? AND scope_digest=?",
                          (tid, kit.digest(EPOCH, scope))).fetchone()[0]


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
    first = act(kit, T0 + 100)
    read(kit, "camera", CAMERA, 1 - old, 8, T0 + 110)
    second = act(kit, T0 + 150)
    return first, second


# ---- 18.1: camera and word ------------------------------------------------------------------------------------------

def test_one_reading_between_the_change_s_start_and_the_act_gives_no_outcome(tmp_path):
    """Case (a): the change test's start (#15) is one reading before the act's horizon. Judged once, stored."""
    kit = kit_of(tmp_path)
    told(kit)
    read(kit, "camera", CAMERA, 1, 1, T0 + 15)
    tid = act(kit, T0 + 100)
    read(kit, "camera", CAMERA, 1, 6, T0 + 200)
    change = kit.answer(SCOPE, T0 + 500, confirm=True, since=15)
    assert outcome(kit, tid) == (None, None)
    assert judged(kit, tid) == (change["id"], "too_few_readings")
    assert settle(kit, T0 + 600)["refused"] == NONE                  # stored: not judged or counted again


@pytest.mark.parametrize("old", [0, 1])
def test_an_act_that_held_the_new_relation_gets_no_outcome_and_its_neighbour_that_held_the_old_one_is_wrong(
        tmp_path, monkeypatch, old):
    """Case (b), in both directions of the camera's turn: one recompute, of the relation after the change (both acts'
    readings end at the same bound); each act's held relation is the one stored with its trace. The next settlement
    recomputes nothing."""
    kit = kit_of(tmp_path)
    first, second = turned(kit, old)
    assert (held(kit, first), held(kit, second)) == (old, 1 - old)
    cid = kit.change(SCOPE, 15, T0 + 500)
    calls = []
    real = trace._undone
    monkeypatch.setattr(trace, "_undone", lambda *a: calls.append(1) or real(*a))
    assert settle(kit, T0 + 500)["refused"] == NONE | {"held_new_relation": 1}
    assert len(calls) == 1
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
    tid = act(kit, T0 + 100)
    read(kit, "camera", CAMERA, 0, 3, T0 + 200)
    change = kit.answer(SCOPE, T0 + 500, confirm=True, since=15)
    assert outcome(kit, tid) == (None, None)
    assert judged(kit, tid) == (change["id"], "relation_undecided")


def test_the_harness_may_lower_wrong_min_readings(tmp_path):
    """With wrong_min_readings 1, case (a)'s act is wrong: the setting is the one the settlement reads."""
    kit = kit_of(tmp_path, wrong_min_readings=1)
    told(kit)
    read(kit, "camera", CAMERA, 1, 1, T0 + 15)
    tid = act(kit, T0 + 100)
    read(kit, "camera", CAMERA, 1, 6, T0 + 200)
    kit.answer(SCOPE, T0 + 500, confirm=True, since=15)
    assert outcome(kit, tid) == ("wrong", "owner")


# ---- the window, a later confirmation, order ------------------------------------------------------------------------

def _refused_with_a_full_window(tmp_path, name="individual.sqlite"):
    """Case (a), then twelve more readings of the camera: the window would close."""
    kit = kit_of(tmp_path, name=name)
    told(kit)
    read(kit, "camera", CAMERA, 1, 1, T0 + 15)
    tid = act(kit, T0 + 100)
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
    tid = act(kit, T0 + 100)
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
    tid = act(kit, T0 + 100, "mechanism", stratum="d.mechanism")
    assert held(kit, tid, "mechanism") == 0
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


def test_a_mechanism_scope_awaits_its_references_and_only_18_2_is_read_again(tmp_path, monkeypatch):
    """Four readings after the act: 18.1 met, the references not yet in. Stored as `awaiting_references` (counted at
    each settlement), and later settlements read 18.2 alone, with no recompute; once both roots say it within the
    window's readings, the act is wrong."""
    kit, tid = _mechanism(tmp_path, few)
    cid = judged(kit, tid, "mechanism")[0]
    assert outcome(kit, tid, "mechanism") == (None, None)
    assert judged(kit, tid, "mechanism") == (cid, "awaiting_references")
    calls = []
    real = trace._undone
    monkeypatch.setattr(trace, "_undone", lambda *a: calls.append(1) or real(*a))
    assert settle(kit, T0 + 600)["refused"] == NONE | {"awaiting_references": 1}
    corroborating(kit)
    settle(kit, T0 + 700)
    assert outcome(kit, tid, "mechanism") == ("wrong", "owner") and judged(kit, tid, "mechanism") == (cid, None)
    assert calls == []


def twelve(kit):
    """Eight more camera readings: twelve after the act's horizon, no reference reading among them."""
    read(kit, "camera", CAMERA, 1, 8, T0 + 300 + 8 * DAY)


def roots(kit):
    """Both reference roots say the mechanism turned."""
    read(kit, "reference", "ref-1", 1, 3, T0 + 300 + 8 * DAY)
    read(kit, "reference", "ref-2", 1, 3, T0 + 310 + 8 * DAY)


@pytest.mark.parametrize("then, expected", [(roots, (("wrong", "owner"), None)),
                                            (twelve, ((None, None), "not_corroborated"))])
def test_a_waiting_mechanism_scope_survives_expiry(tmp_path, then, expected):
    """The reviewer's probe: four camera readings after the act's horizon, every reading expires (sweep 8 days
    later), then the readings arrive. Never `evidence_expired`: 18.1 and the bound are not read again. Both roots
    corroborate: wrong. Twelve camera readings and no reference reading among them: `not_corroborated`, final."""
    kit, tid = _mechanism(tmp_path, few)
    cid = judged(kit, tid, "mechanism")[0]
    assert governance.sweep(kit.db, T0 + 500 + 8 * DAY)["consolidated"] > 0
    assert kit.db.execute("SELECT count(*) FROM evidence").fetchone() == (0,)
    settle(kit, T0 + 500 + 8 * DAY)
    assert judged(kit, tid, "mechanism") == (cid, "awaiting_references")
    then(kit)
    settle(kit, T0 + 600 + 8 * DAY)
    assert (outcome(kit, tid, "mechanism"), judged(kit, tid, "mechanism")) == (expected[0], (cid, expected[1]))
    before = scope_rows(kit)
    assert settle(kit, T0 + 700 + 8 * DAY)["refused"] == NONE
    assert scope_rows(kit) == before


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
        tid = act(kit, T0 + 100, "mechanism", stratum="d.mechanism")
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
    """Spec 18.1 ii's recompute deletes readings and changes inside a savepoint and rolls them back (_mechanism
    checks the evidence across the answer's own settlement), also when it raises midway (the judgement is cleared, so
    it is made again and the fault is met)."""
    kit, tid = _mechanism(tmp_path, few)
    tables = ("evidence", "changepoints", "deletion_log")
    before = {t: kit.db.execute(f"SELECT * FROM {t} ORDER BY rowid").fetchall() for t in tables}
    for now in (T0 + 600, T0 + 700):
        with store.write(kit.db):
            kit.db.execute("UPDATE learning_trace_scopes SET judged_change=NULL, judgement=NULL WHERE trace_id=?",
                           (tid,))
        if now == T0 + 600:
            settle(kit, now)
            assert {t: kit.db.execute(f"SELECT * FROM {t} ORDER BY rowid").fetchall() for t in tables} == before

    def fault(*a, **k):
        raise ZeroDivisionError("injected")
    monkeypatch.setattr(trace.beliefs, "_assess", fault)
    with store.write(kit.db):
        with pytest.raises(ZeroDivisionError):
            trace.settle(kit.db, EPOCH, now, at_decision=True)
        assert {t: kit.db.execute(f"SELECT * FROM {t} ORDER BY rowid").fetchall() for t in tables} == before


# ---- what is recomputed ---------------------------------------------------------------------------------------------

def test_a_thousand_refused_scopes_are_recomputed_once_and_never_again(tmp_path, monkeypatch):
    """Review fix 2, counted (not timed): 1,000 acts that had adapted. The answer's settlement recomputes the relation
    after the change once (one bound); each act's held relation is stored with its trace. The next settlement
    recomputes nothing."""
    kit = kit_of(tmp_path)
    told(kit)
    read(kit, "camera", CAMERA, 1, 11, T0 + 15)
    for i in range(1000):
        act(kit, T0 + 100 + i)
        kit.read("camera", CAMERA, 1, at=T0 + 100.5 + i)
    calls = []
    real = trace._undone
    monkeypatch.setattr(trace, "_undone", lambda *a: calls.append(1) or real(*a))
    kit.answer(SCOPE, T0 + 2000, confirm=True, since=15)
    assert len(calls) == 1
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
def test_the_held_relation_a_trace_stores_is_what_the_beliefs_report(tmp_path, name, readings):
    """Second review fix 2: the bit trace._act_scopes gives each scope of an act (the mechanism and every camera with
    a reading, region d), as record.write_trace stores it, equals what beliefs.compute (the mechanism's p_inverted)
    and beliefs.reading_probability (each camera) report at the act; later readings, a later confirmed change and
    the settlement do not change it."""
    kit = kit_of(tmp_path)
    at = T0 + 1
    for channel, root, value, n in readings:
        read(kit, channel, root, value, n, at)
        at += n
    assessed = beliefs._assess(kit.db, EPOCH, detect=False, legacy=False)
    scopes = trace._act_scopes(assessed, {"region": "d"}, kit.digest, EPOCH, kit.instance)
    mechanism = beliefs.compute(kit.db, EPOCH)["mechanism"]["p_inverted"]
    expected = {kit.digest(EPOCH, "mechanism"): 1 if mechanism >= 0.5 else 0}
    for root in sorted({root for channel, root, _, _ in readings if channel == "camera"}):
        p = beliefs.reading_probability(kit.db, EPOCH, "camera", root)
        expected[kit.digest(EPOCH, "camera:" + root)] = 1 if p >= 0.5 else 0
    horizon = kit.horizon()
    tid = record.write_trace(kit.db, epoch_digest=kit.digest(EPOCH), decision_id=kit.decision(T0 + 150),
                             state_version=1, horizon=horizon, stratum="d.camera", rule="rules-v1",
                             features=[0.5], allowed={"act": 1.0}, action="act", confidence=0.9, issued_at=T0 + 150,
                             scopes=scopes)
    query = "SELECT scope_digest, held FROM learning_trace_scopes WHERE trace_id=?"
    assert dict(kit.db.execute(query, (tid,)).fetchall()) == expected
    read(kit, "camera", CAMERA, 1, 9, T0 + 200)
    kit.change("mechanism", horizon + 1, T0 + 300)
    kit.change(SCOPE, horizon + 2, T0 + 310)
    settle(kit, T0 + 400)
    assert dict(kit.db.execute(query, (tid,)).fetchall()) == expected


# ---- off ------------------------------------------------------------------------------------------------------------

def test_with_learning_off_a_confirmation_settles_nothing(tmp_path):
    kit = Kit(tmp_path, mode="off")
    first, _ = turned(kit)
    kit.answer(SCOPE, T0 + 500, confirm=True, since=15)
    assert outcome(kit, first) == (None, None) and judged(kit, first) == (None, None)


@pytest.mark.parametrize("swept", [False, True])
def test_learning_turned_on_after_the_answer_judges_the_change_at_the_next_settlement(tmp_path, swept):
    """Second review fix 3: learning off when the owner answered, on again later. The next settlement makes the first
    judgement: exactly as at the answer while the readings are raw; `evidence_expired` for the act whose readings
    after its horizon expired by then (the act that held the new relation needs none of them)."""
    kit = Kit(tmp_path, mode="off")
    first, second = turned(kit)
    cid = kit.answer(SCOPE, T0 + 500, confirm=True, since=15)["id"]
    assert judged(kit, first) == judged(kit, second) == (None, None)
    later = T0 + 500 + (8 * DAY if swept else 100)
    if swept:
        governance.sweep(kit.db, later)
    config.save(kit.db, config.LearningConfig(mode="observe"), later, by="harness")
    settle(kit, later)
    assert (outcome(kit, first), judged(kit, first)) == (((None, None), (cid, "evidence_expired")) if swept else
                                                         (("wrong", "owner"), (cid, None)))
    assert (outcome(kit, second), judged(kit, second)) == ((None, None), (cid, "held_new_relation"))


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


def test_an_act_s_scope_holds_the_relation_it_held_and_only_an_act_has_scopes(tmp_path):
    """Second review fix 2: record.write_trace refuses an act's scope without its held relation (0 or 1), and scored
    scopes on any other action; the schema refuses a row without it and never rewrites it."""
    kit = kit_of(tmp_path)
    told(kit)
    for bad in (None, 2, 0.5, True, "1"):
        with pytest.raises(record.ValidationError, match="relation the act held"):
            kit.act(T0 + 100, held=bad)
    with pytest.raises(record.ValidationError, match="only an act"):
        record.write_trace(kit.db, epoch_digest=kit.digest(EPOCH), decision_id=kit.decision(T0 + 100),
                           state_version=1, horizon=kit.horizon(), stratum="d.camera", rule="rules-v1",
                           features=[0.5], allowed={"defer": 1.0}, action="defer", confidence=0.9,
                           issued_at=T0 + 100, scopes=[kit.scope(SCOPE)])
    tid = act(kit, T0 + 100)
    for bad in (None, 2, 0.5):
        with pytest.raises(Exception):
            kit.db.execute("INSERT INTO learning_trace_scopes(trace_id,scope_digest,scope_kind,root_digest,stratum,"
                           "probability,held) VALUES(?,?,'mechanism',NULL,'d.mechanism',0.9,?)",
                           (tid, kit.digest(EPOCH, "mechanism"), bad))
    with pytest.raises(Exception):                         # fixed once written
        kit.db.execute("UPDATE learning_trace_scopes SET held=1-held WHERE trace_id=?", (tid,))


def test_the_judgement_words_are_closed_and_the_schema_holds_them(tmp_path):
    from neuroscifi.instance import schema
    assert record.JUDGEMENTS == schema.LEARNING_JUDGEMENTS == trace.REFUSALS
    kit = kit_of(tmp_path)
    told(kit)
    tid = act(kit, T0 + 100)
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

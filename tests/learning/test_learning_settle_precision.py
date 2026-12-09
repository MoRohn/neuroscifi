"""learning/trace.py, spec 18 (RECURSIVE R2-C): when a change the owner confirmed makes an act's scope `wrong`. Each case
is built by hand: readings, an act's trace, and the owner's answer through executive.resolve (learning_gapkit.Kit), so
that the settlement runs where the product runs it. The mechanism is told by two reference roots before every act."""
import json

import pytest

from learning_gapkit import CAMERA, EPOCH, T0, Kit
from neuroscifi.instance import store
from neuroscifi.learning import cli as learning_cli
from neuroscifi.learning import config, trace

SCOPE = "camera:" + CAMERA
NONE = {"held_new_relation": 0, "too_few_readings": 0, "not_corroborated": 0}


def kit_of(tmp_path, **settings):
    kit = Kit(tmp_path, mode="observe")
    if settings:
        config.save(kit.db, config.LearningConfig(mode="observe", **settings), T0, by="harness")
    return kit


def read(kit, channel, root, value, n, at):
    """n readings recorded at `at`, `at` + 1, ...; returns the last seq."""
    seq = None
    for i in range(n):
        seq = kit.read(channel, root, value, at=at + i)
    return seq


def told(kit):
    """The mechanism reads 0 from two reference roots (#1 to #8), the camera 0 (#9 to #14)."""
    read(kit, "reference", "ref-1", 0, 4, T0 + 1)
    read(kit, "reference", "ref-2", 0, 4, T0 + 5)
    read(kit, "camera", CAMERA, 0, 6, T0 + 9)


def outcome(kit, tid, scope=SCOPE):
    return kit.db.execute("SELECT outcome, outcome_source FROM learning_trace_scopes WHERE trace_id=? AND "
                          "scope_digest=?", (tid, kit.digest(EPOCH, scope))).fetchone()


def settle(kit, now):
    with store.write(kit.db):
        return trace.settle(kit.db, EPOCH, now, at_decision=True)


# ---- 18.1: camera and word ------------------------------------------------------------------------------------------

def test_one_reading_between_the_change_s_start_and_the_act_gives_no_outcome(tmp_path):
    """Case (a): the change test's start (#15) is one reading before the act's horizon."""
    kit = kit_of(tmp_path)
    told(kit)
    read(kit, "camera", CAMERA, 1, 1, T0 + 15)
    tid = kit.act(T0 + 100)
    read(kit, "camera", CAMERA, 1, 6, T0 + 200)
    kit.answer(SCOPE, T0 + 500, confirm=True, since=15)
    assert outcome(kit, tid) == (None, None)
    assert settle(kit, T0 + 600)["refused"] == NONE | {"too_few_readings": 1}


def test_an_act_that_held_the_new_relation_gets_no_outcome_and_its_neighbour_that_held_the_old_one_is_wrong(
        tmp_path):
    """Case (b): the camera turns at #15. The act at #17 still held the old relation (three readings of the new one
    against six of the old); the act at #25 had adapted (eleven against six)."""
    kit = kit_of(tmp_path)
    told(kit)
    read(kit, "camera", CAMERA, 1, 3, T0 + 15)
    old = kit.act(T0 + 100)
    read(kit, "camera", CAMERA, 1, 8, T0 + 110)
    new = kit.act(T0 + 150)
    assert trace._acted_bit(kit.db, EPOCH, 17, T0 + 100, SCOPE) == 0
    assert trace._acted_bit(kit.db, EPOCH, 25, T0 + 150, SCOPE) == 1
    kit.answer(SCOPE, T0 + 500, confirm=True, since=15)
    assert outcome(kit, old) == ("wrong", "owner")
    assert outcome(kit, new) == (None, None)
    before = kit.rows()
    assert settle(kit, T0 + 600)["refused"] == NONE | {"held_new_relation": 1}     # counted, nothing written
    assert kit.rows() == before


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
    kit = Kit(tmp_path, mode="observe", name=name)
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
    settle(kit, T0 + 700 + 30 * trace.DAY)                       # no final_at: a scope with no outcome is never final
    assert kit.db.execute("SELECT outcome, final_at FROM learning_trace_scopes WHERE trace_id=?",
                          (tid,)).fetchone() == (None, None)


def test_a_later_confirmation_of_the_same_scope_labels_an_act_the_first_one_refused(tmp_path):
    """The owner confirms a second change, starting at #13 (three readings to the act's horizon): wrong."""
    kit, tid = _refused_with_a_full_window(tmp_path)
    settle(kit, T0 + 700)
    kit.answer(SCOPE, T0 + 800, confirm=True, since=13)
    assert outcome(kit, tid) == ("wrong", "owner")


def test_the_outcome_does_not_depend_on_which_came_first(tmp_path, monkeypatch):
    """The readings that close the window before the confirmation, or after it; the window's pass alone before the
    confirmation's pass: the act that held the old relation is wrong, the refused one has no outcome, every time."""
    results = []
    for order in ("readings_first", "answer_first", "window_pass_first"):
        kit = Kit(tmp_path, mode="observe", name=f"{order}.sqlite")
        told(kit)
        read(kit, "camera", CAMERA, 1, 3, T0 + 15)
        old = kit.act(T0 + 100)
        read(kit, "camera", CAMERA, 1, 8, T0 + 110)
        new = kit.act(T0 + 150)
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
    """The schema permits no move back to no outcome: an `unrefuted` the window wrote before the owner answered stays
    `unrefuted` (provisional, and final in its time) when the confirmation does not meet spec 18."""
    kit = kit_of(tmp_path)
    told(kit)
    read(kit, "camera", CAMERA, 1, 1, T0 + 15)
    tid = kit.act(T0 + 100)
    read(kit, "camera", CAMERA, 1, trace.SETTLE_WINDOW, T0 + 200)
    settle(kit, T0 + 300)
    assert outcome(kit, tid) == ("unrefuted", "window")
    kit.answer(SCOPE, T0 + 500, confirm=True, since=15)
    assert outcome(kit, tid) == ("unrefuted", "window")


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


def test_reference_readings_that_corroborate_a_mechanism_change_make_the_act_wrong(tmp_path):
    kit, tid = _mechanism(tmp_path, corroborating)
    assert outcome(kit, tid, "mechanism") == ("wrong", "owner")


def test_without_corroborating_reference_readings_the_mechanism_gets_no_outcome(tmp_path):
    kit, tid = _mechanism(tmp_path, late)
    assert outcome(kit, tid, "mechanism") == (None, None)
    assert settle(kit, T0 + 600)["refused"] == NONE | {"not_corroborated": 1}
    assert outcome(kit, tid, "mechanism") == (None, None)            # and the full window does not settle it


def test_with_no_reference_reading_after_the_act_the_mechanism_gets_no_outcome(tmp_path):
    kit, tid = _mechanism(tmp_path, lambda kit: read(kit, "camera", CAMERA, 1, 4, T0 + 200))
    assert outcome(kit, tid, "mechanism") == (None, None)
    assert settle(kit, T0 + 600)["refused"] == NONE | {"not_corroborated": 1}


def test_with_the_corroboration_gate_at_zero_the_owner_s_confirmation_alone_settles_the_mechanism(tmp_path):
    kit, tid = _mechanism(tmp_path, late, mechanism_corroboration=0)
    assert outcome(kit, tid, "mechanism") == ("wrong", "owner")


def test_the_mechanism_counts_its_camera_and_word_readings_not_the_references(tmp_path):
    kit, _ = _mechanism(tmp_path, corroborating)
    assert trace._readings_between(kit.db, EPOCH, "mechanism", 4, 14) == 3       # #12 to #14; #4 to #11 are references
    assert trace._readings_between(kit.db, EPOCH, "mechanism", 1, 20) == 6
    assert trace._readings_between(kit.db, EPOCH, SCOPE, 1, 20) == 6


def test_the_new_recomputes_leave_evidence_and_changes_as_they_were(tmp_path, monkeypatch):
    """Spec 18.1 ii's recomputes delete readings and changes inside a savepoint and roll them back, also when the
    recompute raises midway."""
    kit, tid = _mechanism(tmp_path, late)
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


# ---- off ------------------------------------------------------------------------------------------------------------

def test_with_learning_off_a_confirmation_settles_nothing(tmp_path):
    kit = Kit(tmp_path, mode="off")
    told(kit)
    read(kit, "camera", CAMERA, 1, 3, T0 + 15)
    tid = kit.act(T0 + 100)
    read(kit, "camera", CAMERA, 1, 8, T0 + 110)
    kit.answer(SCOPE, T0 + 500, confirm=True, since=15)
    assert outcome(kit, tid) == (None, None)


# ---- the settings ---------------------------------------------------------------------------------------------------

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

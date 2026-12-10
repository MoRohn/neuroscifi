"""Spec 19 (RECURSIVE R2-D): a label from an act scope's own later readings, for discovery only. The pure label and
its line; the third pass of trace.settle (raw and consolidated readings alike, once, never on the mechanism, at
`observe` and `propose`, nothing at `off`); the schema's refusals; every reader of an outcome unchanged by labels; the
second gap branch (estimate.evidence_triggered, Newcombe's interval by hand, diagnose.open_or_update) and the texts the
owner reads; the night step aimed at an evidence gap's suspect states, end to end."""
import dataclasses
import functools
import json
from pathlib import Path
import sys

import pytest

from learning_gapkit import CAMERA, DAY, EPOCH, NEUTRAL, OTHER, T0, Kit
from neuroscifi.instance import beliefs, executive, governance, store
from neuroscifi.learning import candidate, cli as learning_cli, config, diagnose, estimate, practice, record, trace
from neuroscifi.learning import cycle as learning
from neuroscifi.learning import rule as seam
from neuroscifi.sleep import cycle

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "sleep"))
import sleep_testkit as sk  # noqa: E402

SCOPE = "camera:" + CAMERA
SMALL = {"n_train": 4, "n_test": 8, "horizon": 8}
NIGHT = T0 + DAY + 60
BUILDING = {"gain_share": 1.0, "readings_since": 0.9}       # in change_building, not in few_readings
QUIET = {"gain_share": -1.0, "readings_since": 0.9}         # in neither cell


def read(kit, root, values, at):
    for i, value in enumerate(values):
        kit.read("camera", root, value, at=at + i)


def act(kit, at, scope=SCOPE, **over):
    """An act scoring `scope` that stores the relation the beliefs hold now, as trace.emit does."""
    assessed = beliefs._assess(kit.db, EPOCH, detect=False, legacy=False)
    return kit.act(at, scope=scope, held=trace.held_bit(assessed, scope), **over)


def labels(kit):
    return {(t, kind): (label, at) for t, kind, label, at in kit.db.execute(
        "SELECT trace_id, scope_kind, label, labelled_at FROM learning_trace_scopes")}


def settle(kit, now):
    with store.write(kit.db):
        return trace.settle(kit.db, EPOCH, now, at_decision=True)


def planted(kit, cell, rest, *, at=T0 + 100, labelled_at=T0 + 5000, inside=BUILDING, outside=QUIET):
    """Acts on the camera labelled straight through record.label_scope: `cell` and `rest` are (scopes, suspects)."""
    out = []
    for (n, suspects), x in ((cell, inside), (rest, outside)):
        for i in range(n):
            tid = kit.act(at + len(out), **x)
            record.label_scope(kit.db, tid, kit.digest(EPOCH, SCOPE), "suspect" if i < suspects else "unsuspected",
                               labelled_at)
            out.append(tid)
    return out


def evidence_kit(tmp_path, name="individual.sqlite", mode="propose", **settings):
    kit = Kit(tmp_path, mode=mode, name=name)
    if settings:
        config.save(kit.db, config.LearningConfig(mode=mode, **settings), T0, by="harness")
    kit.readings(6, value=0)
    return kit


# ---- the label (19.2) -----------------------------------------------------------------------------------------------

def test_the_label_by_hand_four_and_four_suspect_six_and_two_or_four_and_three_not():
    four = [1, 0, 1, 1, 0, 1]                                       # four disagree with held 0, in any order
    assert trace.later_reading_label(0, four + four[::-1]) == "suspect"
    assert trace.later_reading_label(1, [1 - v for v in four + four]) == "suspect"
    assert trace.later_reading_label(0, [1] * 6 + [1, 1, 0, 0, 0, 0]) == "unsuspected"      # 6 + 2
    assert trace.later_reading_label(0, four + [1, 1, 1, 0, 0, 0]) == "unsuspected"         # 4 + 3
    assert trace.later_reading_label(0, [0] * 12) == "unsuspected"
    # the line and e = beliefs.READING_ERROR give the count; it is derived, not set
    assert trace.LABEL_LINE == 0.95 and beliefs.READING_ERROR == 0.1 and trace.LABEL_DISAGREE == 4
    assert trace._differs(4, 2) >= trace.LABEL_LINE > trace._differs(3, 3)
    for bad in ((0, [0] * 11), (2, [0] * 12), (0, [0] * 11 + [2]), (True, [0] * 12)):
        with pytest.raises(ValueError):
            trace.later_reading_label(*bad)


@pytest.mark.parametrize("swept", [False, True])
def test_the_third_pass_labels_camera_scopes_once_from_raw_or_consolidated_readings(tmp_path, swept):
    """Twelve readings of the camera after the act (4 and 4 disagree): suspect; the other camera's twelve (6 and 2):
    unsuspected; a camera with eleven: none yet; the mechanism: never. The window settles the same scopes
    `unrefuted` in the same settlement: any pair of outcome and label stands. Every reading expired first (a sweep
    keeps values and drops times): the same labels."""
    kit = Kit(tmp_path, mode="observe")
    kit.readings(6, value=0)
    kit.readings(6, root=OTHER, value=0)
    kit.readings(6, root="cam-c", value=0)
    first, other, short = act(kit, T0 + 100), act(kit, T0 + 101, "camera:" + OTHER), act(kit, T0 + 102, "camera:cam-c")
    mechanism = act(kit, T0 + 103, "mechanism", stratum="d.mechanism")
    read(kit, CAMERA, [1, 1, 0, 1, 0, 1, 1, 1, 0, 1, 1, 0], T0 + 200)
    read(kit, OTHER, [1] * 6 + [1, 1, 0, 0, 0, 0], T0 + 300)
    read(kit, "cam-c", [1] * 11, T0 + 400)
    now = T0 + 600
    if swept:
        now = T0 + 9 * DAY
        assert governance.sweep(kit.db, now)["consolidated"] > 0
        assert kit.db.execute("SELECT count(*) FROM evidence").fetchone() == (0,)
    out = settle(kit, now)
    assert out["labelled"] == {"suspect": 1, "unsuspected": 1}
    got = labels(kit)
    assert got[(first, "camera")] == ("suspect", now) and got[(other, "camera")] == ("unsuspected", now)
    assert got[(short, "camera")] == (None, None) and got[(mechanism, "mechanism")] == (None, None)
    assert kit.db.execute("SELECT outcome FROM learning_trace_scopes WHERE trace_id=?", (first,)).fetchone() == \
        ("unrefuted",)
    read(kit, "cam-c", [1], now + 10)
    assert settle(kit, now + 20)["labelled"] == {"suspect": 1, "unsuspected": 0}
    before = labels(kit)
    assert settle(kit, now + 30)["labelled"] == {"suspect": 0, "unsuspected": 0} and labels(kit) == before


def test_a_label_is_written_at_observe_and_propose_from_the_owner_s_answer_and_never_at_off(tmp_path):
    """The label is part of settlement: the owner's answer settles at observe and propose, nothing at off."""
    got = {}
    for mode in ("off", "observe", "propose"):
        kit = Kit(tmp_path, mode=mode, name=f"{mode}.sqlite")
        kit.readings(6, value=0)
        tid = act(kit, T0 + 100)
        read(kit, CAMERA, [1] * 12, T0 + 200)
        kit.answer("camera:" + OTHER, T0 + 500, confirm=False)
        got[mode] = labels(kit)[(tid, "camera")][0]
        kit.db.close()
    assert got == {"off": None, "observe": "suspect", "propose": "suspect"}


def test_the_label_pass_does_its_reading_once_per_scope(tmp_path, monkeypatch):
    """Counted: 1,000 unlabelled camera scopes with their twelve readings: one pass labels them all (one count and
    one read of values each); the next pass does no reading work."""
    kit = Kit(tmp_path, mode="observe")
    kit.readings(6, value=0)
    held = trace.held_bit(beliefs._assess(kit.db, EPOCH, detect=False, legacy=False), SCOPE)
    for i in range(1000):
        kit.act(T0 + 100 + i, held=held)
    read(kit, CAMERA, [1] * 12, T0 + 2000)
    counted, values = [], []
    real_count, real_values = executive._new_events, trace._later_values
    monkeypatch.setattr(trace.executive, "_new_events", lambda *a: counted.append(1) or real_count(*a))
    monkeypatch.setattr(trace, "_later_values", lambda *a: values.append(1) or real_values(*a))
    assert settle(kit, T0 + 3000)["labelled"] == {"suspect": 1000, "unsuspected": 0}
    assert len(values) == 1000 and len(counted) == 1000         # the window's count; the label pass counts none
    counted.clear()
    values.clear()
    assert settle(kit, T0 + 3100)["labelled"] == {"suspect": 0, "unsuspected": 0}
    assert counted == [] and values == []


def test_scopes_of_a_dormant_camera_cost_the_label_pass_no_reading_of_their_own(tmp_path, monkeypatch):
    """Review fix 4, counted: 1,000 unlabelled scopes on a camera with fewer than twelve readings after them. Each pass
    reads that camera once (_ready_below) and no scope's readings; once the twelfth reading arrives, one pass reads
    each scope's values once and labels them all."""
    kit = Kit(tmp_path, mode="observe")
    kit.readings(6, value=0)
    for i in range(1000):
        kit.act(T0 + 100 + i, held=0)
    read(kit, CAMERA, [1] * 11, T0 + 2000)
    counted, values, ready = [], [], []
    for module, name, calls in ((trace.executive, "_new_events", counted), (trace, "_later_values", values),
                                (trace, "_ready_below", ready)):
        real = getattr(module, name)
        monkeypatch.setattr(module, name, lambda *a, real=real, calls=calls: calls.append(1) or real(*a))
    for now in (T0 + 3000, T0 + 3100):
        with store.write(kit.db):
            assert trace._label(kit.db, EPOCH, kit.digest, now) == {"suspect": 0, "unsuspected": 0}
    assert (counted, values, len(ready)) == ([], [], 2)
    read(kit, CAMERA, [1], T0 + 3200)
    with store.write(kit.db):
        assert trace._label(kit.db, EPOCH, kit.digest, T0 + 3300) == {"suspect": 1000, "unsuspected": 0}
    assert (counted, len(values), len(ready)) == ([], 1000, 3)


def test_a_label_is_set_once_with_its_time_and_never_on_the_mechanism_at_the_sql_level(tmp_path):
    kit = Kit(tmp_path, mode="observe")
    tid = kit.act(T0 + 100)
    mechanism = kit.act(T0 + 101, scope="mechanism", stratum="d.mechanism")
    camera, mech = kit.digest(EPOCH, SCOPE), kit.digest(EPOCH, "mechanism")
    update = "UPDATE learning_trace_scopes SET label=?, labelled_at=? WHERE trace_id=? AND scope_digest=?"
    for bad in (("suspect", None), (None, T0 + 200), ("wrong", T0 + 200)):
        with pytest.raises(Exception):
            kit.db.execute(update, (*bad, tid, camera))
    with pytest.raises(Exception, match="never on the mechanism|CHECK"):
        kit.db.execute(update, ("suspect", T0 + 200, mechanism, mech))
    kit.db.execute(update, ("suspect", T0 + 200, tid, camera))
    for again in (("unsuspected", T0 + 200), ("suspect", T0 + 300), (None, None)):
        with pytest.raises(Exception, match="written once"):
            kit.db.execute(update, (*again, tid, camera))
    with pytest.raises(Exception):
        kit.db.execute("INSERT INTO learning_trace_scopes(trace_id,scope_digest,scope_kind,root_digest,stratum,"
                       "probability,held,label,labelled_at) VALUES(?,?,'mechanism',NULL,'d.mechanism',0.9,1,"
                       "'suspect',?)", (tid, mech, T0))
    with pytest.raises(record.Conflict):
        record.label_scope(kit.db, tid, camera, "unsuspected", T0 + 400)
    with pytest.raises(record.Conflict):
        record.label_scope(kit.db, mechanism, mech, "suspect", T0 + 400)
    with pytest.raises(record.ValidationError):
        record.label_scope(kit.db, mechanism, camera, "error", T0 + 400)
    assert record.LABELS == trace.record.schema.LEARNING_LABELS == ("suspect", "unsuspected")
    index = kit.db.execute("SELECT sql FROM sqlite_master WHERE name='learning_trace_scopes_unlabelled'").fetchone()
    assert "WHERE label IS NULL AND scope_kind != 'mechanism'" in index[0]


# ---- nothing that reads an outcome reads a label (19.3) ---------------------------------------------------------------

def test_every_reader_of_an_outcome_gives_the_same_figures_with_and_without_labels(tmp_path):
    """Error share, confident errors (estimate and the feature's counts), Brier, the signature and candidate.keep's
    kept sets: the same before and after every act scope is labelled suspect."""
    kit = Kit(tmp_path)
    kit.readings(12)
    tids = [kit.wrong(T0 + 100 + i, probability=0.9) for i in range(4)] + \
        [kit.unrefuted(T0 + 200 + i, probability=0.85) for i in range(10)]

    def figures():
        shown = estimate.estimate(kit.db, T0 + 1000)
        for item in shown["strata"]:
            item.pop("later_readings")
        return (shown, estimate.signature(kit.db, "d.camera"), estimate.outcomes(kit.db),
                seam._counts(kit.db, EPOCH, SCOPE, "camera", "d.camera", kit.digest),
                candidate.kept_sets(kit.db, "lg_" + "0" * 32, "V1"), estimate.triggered(kit.db, 3, 0.1))
    before = figures()
    for tid in tids:
        record.label_scope(kit.db, tid, kit.digest(EPOCH, SCOPE), "suspect", T0 + 900)
    assert figures() == before
    later = estimate.estimate(kit.db, T0 + 1000)["strata"]
    camera = next(item for item in later if item["stratum"] == "d.camera")["later_readings"]
    assert (camera["unit"], camera["labelled"], camera["suspect"], camera["reads_as"]) == \
        ("decisions", 14, 14, "did not fit; not an error count")
    assert camera["share"]["value"] == 1.0


# ---- the second gap branch (19.4, 19.6) -------------------------------------------------------------------------------

def test_newcombe_s_lower_end_by_hand():
    """6 suspects of 8 in the cell, 1 of 12 in the rest. The 90 % Wilson intervals (z = 1.6449): 6/8 from 0.460153,
    1/12 up to 0.301168; lower = (0.75 - 0.083333) - sqrt((0.75 - 0.460153)^2 + (0.301168 - 0.083333)^2)
    = 0.666667 - sqrt(0.084011 + 0.047452) = 0.666667 - 0.362578 = 0.304088."""
    from neuroscifi.mcs import competence

    assert competence._wilson(6, 8)["interval"][0] == pytest.approx(0.460153, abs=1e-6)
    assert competence._wilson(1, 12)["interval"][1] == pytest.approx(0.301168, abs=1e-6)
    assert estimate.newcombe_low(6, 8, 1, 12) == pytest.approx(0.304088, abs=1e-6)


_TRACES = iter(range(1, 1_000_000))


def _decisions(n, stratum, label, *, scopes=1, kind="camera", at=T0, **x):
    """`n` decisions (distinct traces) of `stratum`, each with `scopes` labelled scopes: the first `label`, the others
    unsuspected (a decision is suspect when any of its scopes is)."""
    out = []
    for _ in range(n):
        trace_id = f"lt_{next(_TRACES):032x}"
        for i in range(scopes):
            out.append(estimate.Labelled(trace_id, f"{i:016x}", kind, f"{i:016x}", stratum,
                                         label if i == 0 else "unsuspected", at, QUIET | x, T0, 1, "e" * 16, 1))
    return out


def _cell(n, label, scopes=1):
    return _decisions(n, "d.camera", label, scopes=scopes, gain_share=0.6)


def test_the_cells_come_from_the_decision_s_features_and_the_rule_is_pure():
    few = estimate.FEW_READINGS
    assert few == pytest.approx(0.2339393778)
    rows = (_cell(6, "suspect") + _cell(2, "unsuspected") + _decisions(1, "d.camera", "suspect")
            + _decisions(11, "d.camera", "unsuspected"))
    (stratum, cause, support, figures), = estimate.evidence_triggered(rows, 5, 0.03)
    assert (stratum, cause, len(support)) == ("d.camera", "change_building", 6)
    assert figures == {"cell_labelled": 8, "cell_suspect": 6, "rest_labelled": 12, "rest_suspect": 1,
                       "difference_low": pytest.approx(0.304088, abs=1e-6)}
    assert estimate.evidence_triggered(rows, 7, 0.03) == []               # fewer than k suspects in the cell
    assert estimate.evidence_triggered(rows, 5, 0.31) == []               # the lower end not above the margin
    assert estimate.evidence_triggered(rows, 0, 0.03) == []               # k = 0: the branch is off
    rest = _decisions(12, "d.camera", "unsuspected")
    at_edge = _decisions(6, "d.camera", "suspect", readings_since=few) + rest
    assert [c for _, c, _, _ in estimate.evidence_triggered(at_edge, 5, 0.03)] == ["few_readings"]
    above = _decisions(6, "d.camera", "suspect", readings_since=few + 1e-6) + rest
    assert estimate.evidence_triggered(above, 5, 0.03) == []
    alone = _cell(8, "suspect")                                            # no rest: nothing
    assert estimate.evidence_triggered(alone, 5, 0.03) == []
    assert estimate.evidence_triggered(alone + _decisions(1, "d.word", "unsuspected", kind="word"), 5, 0.03) == []


@pytest.mark.parametrize("scopes", [1, 2, 3])
def test_the_contrast_counts_decisions_so_more_scopes_per_decision_give_the_same_lower_end(scopes):
    """The reviewer's probe (spec 19.12): the same decisions with 1, 2 or 3 scopes each give the same figures and
    the same lower end; counted in scopes, 3 scopes each would narrow the interval."""
    rows = (_cell(6, "suspect", scopes) + _cell(2, "unsuspected", scopes)
            + _decisions(1, "d.camera", "suspect", scopes=scopes) + _decisions(11, "d.camera", "unsuspected",
                                                                                scopes=scopes))
    (_, cause, support, figures), = estimate.evidence_triggered(rows, 5, 0.03)
    assert cause == "change_building" and len({o.trace for o in support}) == 6
    assert figures == {"cell_labelled": 8, "cell_suspect": 6, "rest_labelled": 12, "rest_suspect": 1,
                       "difference_low": pytest.approx(0.304088, abs=1e-6)}


def test_k_is_met_only_by_distinct_decisions_and_a_decision_is_judged_per_stratum_by_its_own_scopes():
    """Two decisions with three suspect scopes each are two suspect decisions: below k = 5. A decision with a suspect
    camera scope and an unsuspected word scope is suspect in d.camera and unsuspected in d.word."""
    rest = _decisions(12, "d.camera", "unsuspected")
    two = [o._replace(label="suspect") for o in _cell(2, "suspect", scopes=3)]
    assert len(two) == 6 and estimate.evidence_triggered(two + rest, 5, 0.03) == []
    assert len(estimate.evidence_triggered(two + _cell(3, "suspect") + rest, 5, 0.03)) == 1
    camera = _cell(6, "suspect")
    word = [o._replace(stratum="d.word", kind="word", scope="w" * 16, label="unsuspected") for o in camera]
    rows = camera + word + rest + _decisions(12, "d.word", "unsuspected", kind="word")
    assert [(s, c) for s, c, _, _ in estimate.evidence_triggered(rows, 5, 0.03)] == [("d.camera", "change_building")]
    shown = estimate._later_readings(camera + word + rest)
    assert (shown["unit"], shown["labelled"], shown["suspect"]) == ("decisions", 18, 6)


def test_an_evidence_gap_opens_per_cell_with_its_suspect_traces_and_only_at_propose(tmp_path):
    kit = evidence_kit(tmp_path)
    tids = planted(kit, (8, 6), (12, 1))
    observe = evidence_kit(tmp_path, name="observe.sqlite", mode="observe")
    planted(observe, (8, 6), (12, 1))
    assert diagnose.open_or_update(observe.db, T0 + 6000) == [] and observe.gaps() == []
    done = diagnose.open_or_update(kit.db, T0 + 6000)
    assert [(d["stratum"], d["cause"], d["opened"], d["status"]) for d in done] == \
        [("d.camera", "change_building", True, "open")]
    (gid, stratum, cause, status, scope, wrong, word, values), = kit.gaps()
    assert (cause, status, scope, wrong, word) == ("change_building", "open", None, 0, "search")
    figures = record.gap_figures(values)
    assert {k: figures[k] for k in estimate.EVIDENCE_FIGURES} == {
        "cell_labelled": 8, "cell_suspect": 6, "rest_labelled": 12, "rest_suspect": 1,
        "difference_low": pytest.approx(0.304088, abs=1e-6)}
    assert all(figures[k] == 0 for k in record.GAP_FIGURES if k not in estimate.EVIDENCE_FIGURES)
    suspects = tids[:6]
    assert {r for k, r in kit.refs(gid) if k == "trace"} == set(suspects)
    assert diagnose.open_or_update(kit.db, T0 + 6100) == []                 # idempotent
    assert candidate._failing_states(kit.db, gid) and len(candidate._failing_states(kit.db, gid)) == 6


def test_uniform_suspects_open_no_gap_and_k_zero_turns_the_branch_off(tmp_path):
    kit = evidence_kit(tmp_path)
    planted(kit, (10, 5), (10, 5))
    assert diagnose.open_or_update(kit.db, T0 + 6000) == [] and kit.gaps() == []
    off = evidence_kit(tmp_path, name="off.sqlite", evidence_k=0)
    planted(off, (8, 6), (12, 1))
    assert diagnose.open_or_update(off.db, T0 + 6000) == [] and off.gaps() == []
    on = evidence_kit(tmp_path, name="on.sqlite")
    planted(on, (8, 6), (12, 1))
    assert [g[2] for g in on.gaps()] == [] and len(diagnose.open_or_update(on.db, T0 + 6000)) == 1


def _wide(kit, at, n, suspect, x, labelled_at, scopes=3):
    """`n` decisions each scoring `scopes` cameras, the first scope of each of the first `suspect` labelled suspect,
    the others unsuspected."""
    roots = [CAMERA, OTHER, "cam-c"][:scopes]
    for i in range(n):
        tid = record.write_trace(
            kit.db, epoch_digest=kit.digest(EPOCH), decision_id=kit.decision(at + i), state_version=1,
            horizon=kit.horizon(), stratum="d.camera", rule="rules-v1",
            features=[(NEUTRAL | x)[name] for name in seam.features.NAMES], allowed={"act": 1.0},
            action="act", confidence=0.9, issued_at=at + i, scopes=[kit.scope("camera:" + r) for r in roots])
        for j, root in enumerate(roots):
            record.label_scope(kit.db, tid, kit.digest(EPOCH, "camera:" + root),
                               "suspect" if i < suspect and j == 0 else "unsuspected", labelled_at)


def test_a_closed_evidence_gap_reopens_only_on_decisions_labelled_after_it(tmp_path):
    """The reopen rule in decisions: after the close, two new suspect decisions of three scopes each (six suspect
    scope labels) are two suspect decisions, below k; eight new cell decisions with six suspect, against twelve new
    rest decisions, reopen it."""
    kit = evidence_kit(tmp_path)
    planted(kit, (8, 6), (12, 1))
    gid = diagnose.open_or_update(kit.db, T0 + 6000)[0]["gap"]
    record.move_gap(kit.db, gid, "open", "closed", T0 + 6100, next_word="wait_for_outcomes")
    _wide(kit, T0 + 6200, 2, 2, BUILDING, T0 + 6300)
    _wide(kit, T0 + 6250, 12, 0, QUIET, T0 + 6300)
    assert diagnose.open_or_update(kit.db, T0 + 6400) == []                 # two suspect decisions after: not again
    _wide(kit, T0 + 6500, 8, 6, BUILDING, T0 + 7000)
    _wide(kit, T0 + 6600, 12, 1, QUIET, T0 + 7000)
    (entry,) = diagnose.open_or_update(kit.db, T0 + 7100)
    assert (entry["gap"], entry["reopened"], entry["status"]) == (gid, True, "open")


def test_the_owner_branch_runs_first_and_is_unchanged(tmp_path):
    kit = evidence_kit(tmp_path)
    for i in range(3):
        kit.wrong(T0 + 50 + i, confident_errors=0.5)
    planted(kit, (8, 6), (12, 1))
    done = diagnose.open_or_update(kit.db, T0 + 6000)
    assert [d["cause"] for d in done][-1] == "change_building" and len(done) == 2
    owner = done[0]
    assert owner["cause"] not in diagnose.EVIDENCE_CAUSES
    assert all(owner["figures"][k] == 0 for k in estimate.EVIDENCE_FIGURES)


# ---- what the owner reads (19.3) ----------------------------------------------------------------------------------------

def test_the_texts_of_an_evidence_gap_hold_no_wrong_and_no_error(tmp_path):
    for cause in diagnose.EVIDENCE_CAUSES:
        text = diagnose.evidence_sentence(cause)
        assert text.startswith("Your readings after some acts did not fit what Neuro acted on, mostly when ")
        assert text.endswith("; Neuro will practise these situations.")
        assert "wrong" not in text.lower() and "error" not in text.lower()
    assert diagnose.evidence_sentence("poor_decision") is None
    kit = evidence_kit(tmp_path)
    planted(kit, (8, 6), (12, 1))
    gid = diagnose.open_or_update(kit.db, T0 + 6000)[0]["gap"]
    args = type("Args", (), {"limit": 50, "id": gid})()
    _, lines = learning_cli._cmd_gaps(kit.db, args, T0 + 6100)
    assert lines[1].strip() == diagnose.evidence_sentence("change_building")
    shown, _ = learning_cli._cmd_show(kit.db, args, T0 + 6100)
    assert shown["says"] == diagnose.evidence_sentence("change_building")
    assert set(shown["figures"]) == set(estimate.EVIDENCE_FIGURES) and "next_values" not in shown
    for line in lines + [shown["says"]]:
        assert "wrong" not in line.lower() and "error" not in line.lower()
    status = learning_cli.status(kit.db)["lines"]
    assert "Later readings: 20 act scopes labelled, 7 did not fit; not an error count." in status


# ---- the settings ----------------------------------------------------------------------------------------------------

def test_the_evidence_settings_are_optional_validated_and_carried():
    plain = json.loads(config.dump(config.LearningConfig()))
    assert "evidence_k" not in plain and "evidence_margin" not in plain
    assert (config.LearningConfig().evidence_k, config.LearningConfig().evidence_margin) == (5, 0.03)
    cfg = config.LearningConfig(mode="observe", evidence_k=0, evidence_margin=0.08)
    loaded = config.parse(config.dump(cfg))
    assert (loaded.config.evidence_k, loaded.config.evidence_margin, loaded.problem) == (0, 0.08, None)
    carried = learning_cli._replace(cfg, mode="propose")
    assert (carried.evidence_k, carried.evidence_margin) == (0, 0.08)
    for value in (-1, 1.5, True, "5", None, config.EVIDENCE_K_MOST + 1):
        with pytest.raises(config.ValidationError, match="bad_evidence_k"):
            config.LearningConfig(evidence_k=value)
    for value in (-0.01, 0.51, float("nan"), "0.03", True, None):
        with pytest.raises(config.ValidationError, match="bad_evidence_margin"):
            config.LearningConfig(evidence_margin=value)
    good = json.loads(config.dump(config.LearningConfig(mode="propose")))
    assert config.parse(json.dumps(good | {"evidence_k": -1})).problem == "bad_evidence_k"
    assert dataclasses.replace(cfg).evidence_k == 0


# ---- the night step, end to end (19.6) ---------------------------------------------------------------------------------

def test_an_evidence_gap_leads_the_night_to_sets_slices_and_a_test_aimed_at_its_suspect_states(tmp_path,
                                                                                               monkeypatch):
    kit = evidence_kit(tmp_path)
    kit.readings(30, value=1)
    for i in range(10):
        kit.request(T0 + 2000 + i, outcome="informative" if i == 0 else "unanswered")
    planted(kit, (8, 6), (12, 1))
    sk.sleep_on(kit.db, at=T0 + 5000)
    sk.open_gate(monkeypatch)
    # seed 1 since practice-v2 (RECURSIVE R4-B; the generator's version enters every draw): at 11 the search found no
    # candidate to test; seeds 1 to 9 each end with a test
    monkeypatch.setattr(learning, "_seed", lambda cycle_id: 1)
    monkeypatch.setattr(candidate, "search", functools.partial(candidate.search, **SMALL))
    # the night on practice as drawn before spec 20 (RECURSIVE R4-B): a handful of traces, so no match_min and no
    # matching step (tests/learning/test_learning_matched.py has it), the probes aiming practice at the suspect states
    monkeypatch.setattr(learning, "_match_min", lambda db: 0)
    monkeypatch.setattr(learning, "_match", lambda *a: (None, None))
    monkeypatch.setattr(learning, "_lacking", lambda db: [])
    opened = cycle.start_now(kit.db, NIGHT, by="owner:test")
    assert opened["action"] == "opened", opened
    cid = opened["cycle"]
    for n in range(1, learning.N + 1):
        learning.step(kit.db, cid, n, None, now=NIGHT + n)
    ran = [json.loads(r)["ran"] for (r,) in kit.db.execute(
        "SELECT result FROM learning_experiments WHERE cycle_id=? ORDER BY substep", (cid,))]
    assert ran[:2] == ["detect", "sets"] and "slice" in ran and ran[-1] == "test"
    (gid, _, cause, status, *_), = kit.gaps()
    assert cause == "change_building" and status != "open"
    states = candidate._failing_states(kit.db, gid)
    assert len(states) == 6 and learning.signature(kit.db, gid)["states"] == states
    design = json.loads(kit.db.execute("SELECT design FROM learning_experiments WHERE gap_id=? AND kind='search' AND cycle_id IS NULL",
                                       (gid,)).fetchone()[0])
    assert design["seeded"] and design["states"] == 6                     # practice aimed at the suspect states
    assert kit.db.execute("SELECT count(*) FROM learning_experiments WHERE gap_id=? AND kind='test'",
                          (gid,)).fetchone()[0] == 1
    lines = learning.summary(kit.db, cid)["lines"]
    assert diagnose.evidence_sentence("change_building") in lines
    assert [list(x) for x in practice.signature(learning.signature(kit.db, gid))["states"]] == states
    kit.db.close()

"""What the owner reads of learning (RECURSIVE R8-A): `nsf learning status` (learning/status.py) on a constructed
individual with one evidence gap, no candidate and two nights whose practice failed its fidelity check and then waited
(the usual record after spec 20.9), every figure against the database; the night read from its rows, never
recomputed; the fixed sentence at `propose` only; a candidate waiting for the owner and the decisions one changed; the
line `nsf mcs status` shows (absent at `off`, its output then the same as without this package); and the
self-description's `development.learning` (absent at `off`, owner scope only)."""
import json

import pytest

from learning_gapkit import CAMERA, EPOCH, T0
from learning_ownerkit import FAILED, NIGHT, POOL, individual, waiting_candidate
from neuroscifi import cli, self_description
from neuroscifi.learning import cli as learning_cli
from neuroscifi.learning import config, estimate, explain, practice, record, status
from neuroscifi.learning import cycle as learning
from neuroscifi.mcs import status as mcs_status

LATER = NIGHT + 3 * 86_400.0


def _status(db, now=LATER):
    return learning_cli.status(db, now)


def _set(db, mode, at=LATER):
    config.save(db, config.LearningConfig(mode=mode, match_min=30), at, by="owner:cli")


def test_learning_status_every_figure_of_the_constructed_individual_against_the_database(tmp_path, monkeypatch):
    kit, gap, cycles = individual(tmp_path, monkeypatch)
    db = kit.db
    shown = _status(db)
    out = shown["out"]
    assert (out["mode"], out["practice"], out["match_min"], out["active"], out["active_gap"]) == \
        ("propose", "own", 30, None, None)
    assert out["traces"] == db.execute("SELECT count(*) FROM learning_traces").fetchone()[0] == 40
    assert out["traces_settled"] == 0 and out["outcomes"] == {} and out["outcome_sources"] == {}
    assert out["scope_outcomes"] == {"open": 40}
    assert out["labels"] == {"suspect": 7, "unsuspected": 33}
    assert out["gaps"] == {"investigating": 1} and out["gaps_by_cause"] == {"investigating:change_building": 1}
    assert [(g["id"], g["cause"], g["stratum"], g["next_word"]) for g in out["open_gaps"]] == \
        [(gap, "change_building", "d.camera", "search")]
    assert out["experiments"] == {}                     # nothing searched or tested: the gate refused practice
    assert out["night_steps"] == db.execute("SELECT count(*) FROM learning_experiments WHERE cycle_id IS NOT NULL"
                                            ).fetchone()[0] == 4
    assert out["candidates"] == {} and out["uses"] == 0 and out["last_uses"] == []
    assert out["policy"] is None and out["waiting_for_you"] == []
    (stratum,) = out["estimates"]
    assert stratum["stratum"] == "d.camera" and stratum["settled"] == 0
    assert stratum["later_readings"] == {"labelled": 40, "suspect": 7, "reads_as": estimate.LATER_READINGS_READ}
    night = out["last_night"]
    assert night["cycle"] == cycles[-1] and night["gaps"] == [gap]
    assert [(r["ran"], r["stopped"], r["fidelity"], r["n"], r["decisions"]) for r in night["rows"]] == \
        [("detect", None, None, None, 0), ("sets", "practice_unmatched", FAILED, 0, 0)]
    assert night["spent"]["decisions"] == 0 and night["budget"] == dict(config.LearningConfig().night)
    spent = db.execute("SELECT json_extract(cost, '$.decisions') FROM learning_experiments WHERE cycle_id=? AND "
                       "substep=2", (cycles[0],)).fetchone()[0]
    assert spent == POOL
    lines = shown["lines"]
    assert lines[:2] == ["Learning is propose.", status.PROPOSE_SENTENCE]
    for line in ("Decisions traced: 40 (0 closed).", "Act outcomes: 0 wrong, 0 unrefuted, 40 still open.",
                 "Later readings: 40 act scopes labelled, 7 did not fit; not an error count.",
                 "Gaps: 1 investigating.",
                 f"  {gap}: investigating, in camera decisions while a change signal stayed below the threshold "
                 "(d.camera); cause change_building: the decisions were made while a change seemed to be building up.",
                 "Experiments run: none (no practice has been searched or tested).",
                 "Candidates: none. Decisions a candidate changed: 0.", status.NOTHING_WAITS,
                 f"  Gap {gap} was taken up.",
                 "  Practice does not match your situations (F3, F4): nothing is proposed until 30 more of your "
                 "decisions are recorded. The checks that failed: F3: later readings fit differently in practice than "
                 "in your record; F4: practice situations look different from yours. Waiting: 0 of 30 new decisions "
                 "recorded since the check failed."):
        assert line in lines, line
    assert any(line.startswith("Last night that worked on a gap (") and line.endswith(f"cycle {cycles[-1]}):")
               for line in lines)
    assert json.loads(json.dumps(out)) == out           # the record is plain JSON


def test_learning_status_reads_the_night_from_its_rows_and_never_recomputes_it(tmp_path, monkeypatch):
    kit, gap, cycles = individual(tmp_path, monkeypatch)
    before = _status(kit.db)

    def refused(*args, **kwargs):
        raise AssertionError("status recomputed what the night recorded")
    for module, name in ((learning, "_match"), (learning, "_lacking"), (practice, "fidelity"), (estimate, "mix"),
                         (estimate, "world"), (learning, "step")):
        monkeypatch.setattr(module, name, refused)
    after = _status(kit.db)
    assert after == before
    # the sentence of the gate's own night names the checks its row holds, without the wait
    says = status.night_sentences([(json.loads(r), w, json.loads(c), g) for r, w, c, g in kit.db.execute(
        "SELECT result, result_word, cost, gap_id FROM learning_experiments WHERE cycle_id=? ORDER BY substep",
        (cycles[0],))], 30)
    assert says[1].startswith("Practice does not match your situations (F3, F4)") and "Waiting" not in says[1]


@pytest.mark.parametrize("mode", ["off", "observe"])
def test_learning_status_says_the_experiment_sentence_at_propose_only(tmp_path, monkeypatch, mode, capsys):
    kit, gap, _ = individual(tmp_path, monkeypatch, nights=1)
    assert status.PROPOSE_SENTENCE in _status(kit.db)["lines"]
    _set(kit.db, mode)
    lines = _status(kit.db)["lines"]
    assert status.PROPOSE_SENTENCE not in lines and lines[0] == f"Learning is {mode}."
    assert _status(kit.db)["out"]["experiment_sentence"] is None
    path = kit.db.execute("PRAGMA database_list").fetchone()[2]
    kit.db.close()
    assert cli.main(["learning", "config", "--mode", "propose", "--db", path]) == 0
    printed = capsys.readouterr().out.splitlines()
    assert printed == ["Saved. Learning: propose; costs V1; act outcomes settled by owner.", status.PROPOSE_SENTENCE,
                       "Practice is matched once 30 of your decisions are traced."]
    assert cli.main(["learning", "status", "--db", path]) == 0
    assert status.PROPOSE_SENTENCE in capsys.readouterr().out.splitlines()
    assert cli.main(["learning", "pause", "--db", path]) == 0
    assert status.PROPOSE_SENTENCE not in capsys.readouterr().out
    assert cli.main(["learning", "resume", "--db", path]) == 0
    assert capsys.readouterr().out.splitlines()[-1] == status.PROPOSE_SENTENCE
    assert cli.main(["learning", "config", "--mode", "observe", "--db", path]) == 0
    assert status.PROPOSE_SENTENCE not in capsys.readouterr().out
    assert cli.main(["learning", "config", "--db", path]) == 0          # shown, not set: no sentence
    assert status.PROPOSE_SENTENCE not in capsys.readouterr().out


def test_learning_status_a_candidate_waiting_then_adopted_and_the_decisions_it_changed(tmp_path):
    kit, gap, cid, tid, did = waiting_candidate(tmp_path)
    shown = _status(kit.db, T0 + 400)
    assert shown["out"]["waiting_for_you"] == [{"id": cid, "gap_id": gap}]
    assert (f"Waiting for you: candidate {cid} (gap {gap}) passed its own practice test; `nsf learning adopt {cid}` "
            "adopts it.") in shown["lines"]
    assert status.mcs_line(kit.db) == "Learning: 1 gap open, 0 changes adopted by you; see `nsf learning status`."
    record.activate(kit.db, cid, T0 + 500)
    record.record_use(kit.db, decision_id=did, candidate_id=cid, trace_id=tid, rules_action="act",
                      taken_action="defer", at=T0 + 600)
    shown = _status(kit.db, T0 + 700)
    out = shown["out"]
    assert (out["active"], out["active_gap"], out["uses"], out["candidates"]) == (cid, gap, 1, {"active": 1})
    assert out["last_uses"] == [{"decision_id": did, "candidate_id": cid, "trace_id": tid, "rules_action": "act",
                                 "taken_action": "defer", "at": T0 + 600}]
    assert f"  decision {did} (trace {tid}, candidate {cid}): defer where the rules in force would act." \
        in shown["lines"]
    assert f"Active candidate: {cid}. The executive's rule is rules-v1; the candidate changes no decision until you " \
           "set it to learned-v1." in shown["lines"] and f"  It was built for gap {gap}." in shown["lines"]
    assert status.NOTHING_WAITS in shown["lines"]
    assert status.mcs_line(kit.db) == "Learning: 1 gap open, 1 change adopted by you; see `nsf learning status`."


def _mcs(capsys, path, *extra, without_learning=False, monkeypatch=None):
    if without_learning:
        monkeypatch.setattr(cli, "COMMAND_MODULES", [m for m in cli.COMMAND_MODULES if m != "neuroscifi.learning.cli"])
    try:
        code = cli.main(["mcs", "status", "--db", str(path), *extra])
    finally:
        if without_learning:
            monkeypatch.undo()
    return code, capsys.readouterr().out


def test_learning_mcs_status_line_is_there_while_learning_is_on_and_absent_at_off(tmp_path, monkeypatch, capsys):
    kit, gap, _ = individual(tmp_path, monkeypatch, nights=1)
    path = kit.db.execute("PRAGMA database_list").fetchone()[2]
    _set(kit.db, "off")
    kit.db.close()
    monkeypatch.undo()
    code, off = _mcs(capsys, path)
    code_without, without = _mcs(capsys, path, without_learning=True, monkeypatch=monkeypatch)
    assert code == code_without == 0 and off == without and "Learning:" not in off
    db = learning_cli.store.open_existing(path)
    _set(db, "observe")
    db.close()
    code, on = _mcs(capsys, path)
    assert code == 0
    assert on.splitlines()[-1] == "Learning: 1 gap open, 0 changes adopted by you; see `nsf learning status`."
    assert on.splitlines()[:-1] == without.splitlines()
    code, as_json = _mcs(capsys, path, "--json")
    code_without, json_without = _mcs(capsys, path, "--json", without_learning=True, monkeypatch=monkeypatch)
    assert code == code_without == 0 and "Learning:" not in as_json
    assert json.loads(as_json).keys() == json.loads(json_without).keys()


def test_learning_self_description_section_only_while_learning_is_on_and_for_the_owner(tmp_path, monkeypatch):
    kit, gap, _ = individual(tmp_path, monkeypatch, nights=1)
    db, path = kit.db, kit.db.execute("PRAGMA database_list").fetchone()[2]
    record_ = self_description.build(db, path, LATER, development=True)
    learning_field = record_["development"]["learning"]
    assert learning_field["source"].startswith("learning.explain.short")
    short = self_description.value(record_, "development.learning")
    assert (short["setting"], short["gap"], short["candidate"], short["experiment"]) == \
        ("propose", gap, None, status.PROPOSE_SENTENCE)
    full = explain.build(db, None, LATER)
    assert short["answers"] == {name: full["answers"][name][0] for name in explain.ANSWERS}
    assert record_["development"]["value"] == mcs_status.section(db, path, LATER, "owner")
    agent = self_description.build(db, path, LATER, scope="agent")
    assert "learning" not in agent["development"]
    _set(db, "observe")
    assert self_description.value(self_description.build(db, path, LATER, development=True),
                                  "development.learning")["setting"] == "observe"
    _set(db, "off")
    off = self_description.build(db, path, LATER, development=True)
    assert "learning" not in off["development"]
    assert set(off["development"]) == {"value", "source", "at", "age_seconds"}


def test_learning_status_a_forget_changes_the_counts(tmp_path, monkeypatch):
    from neuroscifi.instance import governance

    kit, gap, _ = individual(tmp_path, monkeypatch, nights=1)
    assert _status(kit.db)["out"]["labels"] == {"suspect": 7, "unsuspected": 33}
    assert governance.forget_camera(kit.db, CAMERA, LATER)["status"] == "forgotten"
    out = _status(kit.db, LATER + 10)["out"]
    assert out["labels"] == {} and out["scope_outcomes"] == {} and out["open_gaps"] == []
    assert out["gaps"] == {"invalidated": 1}
    governance.forget_epoch(kit.db, EPOCH, LATER + 20)
    out = _status(kit.db, LATER + 30)["out"]
    assert out["traces"] == 0 and out["estimates"] == []

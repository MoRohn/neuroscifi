"""`nsf learning` on a scratch individual: status, gaps, show, adopt (which leaves the executive's rule alone and says
so), rollback (to the parent, or to none), pause and resume, config; refusals on stderr with exit 2; plain words with
no claim that anything improved."""
import dataclasses
import json

import pytest

from neuroscifi import cli
from neuroscifi.instance import evidence, executive, store
from neuroscifi.learning import cli as learning_cli
from neuroscifi.learning import config, record
from neuroscifi.learning import status as learning_status
from neuroscifi.learning import rule as seam

T0 = 1_800_000_000.0
E = "desk"
BANNED = ("conscious", "sentient", "aware", "feel", "emotion", "mood", "better", "improv", "smarter", "learned to")


@pytest.fixture
def path(tmp_path, monkeypatch):
    monkeypatch.setattr(learning_cli, "_now", lambda: T0 + 5000)
    where = tmp_path / "individual.sqlite"
    db = store.create(where, T0)
    config.save(db, config.LearningConfig(mode="observe"), T0, by="owner:cli")
    evidence.start_epoch(db, E, T0)
    for k in range(1, 19):
        channel, root = ("camera", "cam-a") if k <= 6 else ("reference", "r1" if k <= 12 else "r2")
        evidence.observe(db, {"id": f"e{k}", "epoch": E, "channel": channel, "action": k % 2, "bit": k % 2,
                              "root": root}, T0 + k)
    executive.decide(db, E, T0 + 100, record=True)
    db.close()
    return where


def nsf(capsys, path, *args, json_=False):
    code = cli.main(["learning", *args, "--db", str(path)] + (["--json"] if json_ else []))
    out, err = capsys.readouterr()
    return code, out, err


def candidates(path, *, parent=False):
    """An eligible candidate (and, with parent, an adopted one it descends from); returns their ids."""
    db = store.open_existing(path)
    try:
        did = db.execute("SELECT max(id) FROM decisions").fetchone()[0]
        gid = record.open_gap(db, stratum="d.mechanism", cause="poor_decision", now=T0 + 200, refs=[("decision", did)],
                              boundary={"state_version": 1, "horizon": 18, "settled": 0, "wrong": 0})
        made = []
        for n in range(2 if parent else 1):
            cid = record.propose(db, gid, destination="procedural", now=T0 + 300 + n,
                                 payload=seam.payload([0.0] * 56 + [0.0, 1.0, 2.0, -1.0]),
                                 parent_id=made[-1] if made else None)
            record.judge(db, cid, training={}, divergence=0.0, test={}, rule_word="eligible", now=T0 + 310 + n)
            if parent and n == 0:
                record.activate(db, cid, T0 + 320)
            made.append(cid)
        return gid, made
    finally:
        db.close()


def test_learning_is_registered_with_the_other_commands():
    assert "neuroscifi.learning.cli" in cli.COMMAND_MODULES


def test_status_shows_the_setting_and_the_counts_in_plain_words(capsys, path):
    code, out, err = nsf(capsys, path, "status")
    assert code == 0 and err == ""
    assert out.splitlines()[0] == "Learning is observe."
    assert "No candidate is active. The executive's rule is rules-v1." in out
    assert "Decisions traced: 1 (0 closed)." in out
    assert not any(word in out.lower() for word in BANNED)
    code, out, _ = nsf(capsys, path, "status", json_=True)
    shown = json.loads(out)
    assert (shown["mode"], shown["traces"], shown["active"], shown["settle_sources"]) == ("observe", 1, None, "owner")


def test_adopt_makes_a_candidate_active_and_leaves_the_executive_rule_alone(capsys, path):
    gid, (cid,) = candidates(path)
    code, out, err = nsf(capsys, path, "adopt", cid)
    assert code == 0 and err == ""
    assert out.splitlines()[0] == f"Candidate {cid}: adopted by you."
    assert "The executive's rule is rules-v1: the candidate changes no decision until you set " \
           "`nsf config --executive-rule learned-v1`." in out
    db = store.open_existing(path)
    assert record.active(db) == cid and store.config(db).executive_rule == "rules-v1"
    assert db.execute("SELECT decision, decided_by FROM improvement_ledger").fetchall() == [("retain", "owner")]
    db.close()
    code, _, err = nsf(capsys, path, "adopt", cid)
    assert code == 2 and "active already" in err


def test_adopt_refuses_a_candidate_learned_v1_cannot_use(capsys, path):
    db = store.open_existing(path)
    did = db.execute("SELECT max(id) FROM decisions").fetchone()[0]
    gid = record.open_gap(db, stratum="d.mechanism", cause="poor_decision", now=T0 + 200, refs=[("decision", did)],
                          boundary={"state_version": 1, "horizon": 18, "settled": 0, "wrong": 0})
    cid = record.propose(db, gid, destination="procedural", now=T0 + 300, payload={"threshold": 0.7})
    record.judge(db, cid, training={}, divergence=0.0, test={}, rule_word="eligible", now=T0 + 310)
    db.close()
    code, out, err = nsf(capsys, path, "adopt", cid)
    assert code == 2 and out == ""
    assert err.strip() == f"nsf learning adopt: Candidate {cid} cannot be used by learned-v1 (it holds no policy " \
                          "for this rule); nothing was adopted."


def test_rollback_returns_to_the_parent_or_to_none(capsys, path):
    _, (parent, child) = candidates(path, parent=True)
    assert nsf(capsys, path, "adopt", child)[0] == 0
    code, out, _ = nsf(capsys, path, "rollback", child)
    assert code == 0 and out.splitlines() == [f"Candidate {child}: rolled back.",
                                             f"Candidate {parent}, its parent, is active again."]
    code, out, _ = nsf(capsys, path, "rollback", parent)
    assert code == 0 and out.splitlines()[1] == "No candidate is active: the rules in force decide."
    db = store.open_existing(path)
    assert record.active(db) is None
    assert [r[0] for r in db.execute("SELECT decision FROM improvement_ledger ORDER BY id")] == \
        ["retain", "retain", "revert", "retain", "revert"]
    db.close()
    code, _, err = nsf(capsys, path, "rollback", parent)
    assert code == 2 and err.startswith("nsf learning rollback: ")


def test_with_learned_v1_a_rollback_gives_the_decision_back_to_rules_v1(capsys, path):
    _, (cid,) = candidates(path)
    nsf(capsys, path, "adopt", cid)
    db = store.open_existing(path)
    store.set_config(db, {"executive_rule": "learned-v1"}, T0 + 400)
    assert executive.decide(db, E, T0 + 1000)["decision"] == "test_reference"
    db.close()
    code, out, _ = nsf(capsys, path, "status")
    assert f"Active candidate: {cid}. The executive's rule is learned-v1." in out
    nsf(capsys, path, "rollback", cid)
    db = store.open_existing(path)
    assert executive.decide(db, E, T0 + 1000)["decision"] == "act"
    db.close()


def test_pause_and_resume_move_between_propose_and_observe_only(capsys, path):
    code, _, err = nsf(capsys, path, "pause")
    assert code == 2 and err.strip() == "nsf learning pause: Learning is observe: there is nothing to pause (only " \
                                        "propose can be)."
    assert nsf(capsys, path, "resume")[0] == 0
    code, out, _ = nsf(capsys, path, "pause")
    assert code == 0 and out.startswith("Learning is paused: the night step stops")
    db = store.open_existing(path)
    assert config.load(db).config.mode == "observe"
    db.close()


def test_pause_resume_and_config_keep_every_other_setting(capsys, path):
    db = store.open_existing(path)
    loaded = config.load(db)
    kept = dataclasses.replace(loaded.config, gap_k=5, gap_tolerance=0.2, final_after_days=3.0)
    config.save(db, kept, T0 + 1, by="owner:cli")
    db.close()
    assert nsf(capsys, path, "resume")[0] == 0
    assert nsf(capsys, path, "pause")[0] == 0
    assert nsf(capsys, path, "config", "--cost-vector", "V3")[0] == 0
    db = store.open_existing(path)
    after = config.load(db).config
    db.close()
    assert (after.gap_k, after.gap_tolerance, after.final_after_days, after.cost_vector) == (5, 0.2, 3.0, "V3")
    carried = {f.name for f in dataclasses.fields(after)} - {"mode", "cost_vector"}
    assert all(getattr(after, name) == getattr(kept, name) for name in carried)


def test_config_shows_and_sets_the_settings(capsys, path):
    code, out, _ = nsf(capsys, path, "config")
    assert code == 0 and out.strip() == "Learning: observe; costs V1; act outcomes settled by owner."
    code, out, _ = nsf(capsys, path, "config", "--mode", "propose", "--cost-vector", "V3", "--settle-sources",
                       "owner+reference")
    assert out.strip() == ("Saved. Learning: propose; costs V3; act outcomes settled by owner+reference.\n"
                           + learning_status.PROPOSE_SENTENCE)       # spec 20.9 (i): said whenever propose is set
    db = store.open_existing(path)
    loaded = config.load(db)
    assert (loaded.config.mode, loaded.config.cost_vector, loaded.config.settle_sources, loaded.set_by) == \
        ("propose", "V3", "owner+reference", "owner:cli")
    db.close()
    with pytest.raises(SystemExit) as refused:          # argparse refuses a word that is not in the list
        nsf(capsys, path, "config", "--settle-sources", "reference")
    assert refused.value.code == 2 and "invalid choice" in capsys.readouterr().err


def test_config_sets_the_practice_and_keeps_every_other_setting(capsys, path):
    db = store.open_existing(path)
    before = config.load(db).config
    db.close()
    code, out, _ = nsf(capsys, path, "config", "--practice", "generic")
    assert code == 0 and out.strip().splitlines()[-1] == \
        "The night's search practises on generic situations, not the gap's own."
    db = store.open_existing(path)
    after = config.load(db).config
    db.close()
    assert after == dataclasses.replace(before, practice="generic")
    code, out, _ = nsf(capsys, path, "config", json_=True)
    assert json.loads(out)["practice"] == "generic"
    nsf(capsys, path, "config", "--practice", "own")
    code, out, _ = nsf(capsys, path, "config")
    assert out.strip() == "Learning: observe; costs V1; act outcomes settled by owner."


def test_config_carries_match_min_and_keeps_every_other_setting(capsys, path):
    db = store.open_existing(path)
    before = config.load(db).config
    db.close()
    code, out, _ = nsf(capsys, path, "config", "--match-min", "90")
    assert code == 0 and out.strip().splitlines()[-1] == "Practice is matched once 90 of your decisions are traced."
    db = store.open_existing(path)
    after = config.load(db).config
    db.close()
    assert after == dataclasses.replace(before, match_min=90)
    code, out, _ = nsf(capsys, path, "config", json_=True)
    assert json.loads(out)["match_min"] == 90
    code, _, err = nsf(capsys, path, "config", "--match-min", "29")
    assert code == 2 and "bad_match_min" in err
    nsf(capsys, path, "config", "--match-min", "60")
    code, out, _ = nsf(capsys, path, "config")
    assert out.strip() == "Learning: observe; costs V1; act outcomes settled by owner."


def test_gaps_and_show_read_the_record(capsys, path):
    code, out, _ = nsf(capsys, path, "gaps")
    assert out.strip() == "No gap is open."
    gid, (cid,) = candidates(path)
    code, out, _ = nsf(capsys, path, "gaps")
    assert out.strip() == f"{gid}  d.mechanism  poor_decision  open"
    code, out, _ = nsf(capsys, path, "show", cid, json_=True)
    shown = json.loads(out)
    assert shown["state"] == "eligible" and shown["payload"]["sha256"] == seam.features.DIGEST
    db = store.open_existing(path)
    tid = db.execute("SELECT id FROM learning_traces").fetchone()[0]
    db.close()
    code, out, _ = nsf(capsys, path, "show", tid, json_=True)
    shown = json.loads(out)
    assert shown["rules_action"] == shown["action"] and len(shown["features"]) == 14
    assert {s["scope_kind"] for s in shown["scopes"]} <= {"camera", "mechanism"}
    for bad, words in (("lx_1", "is not the id of"), ("lt_" + "ab" * 16, "There is no trace")):
        code, _, err = nsf(capsys, path, "show", bad)
        assert code == 2 and words in err

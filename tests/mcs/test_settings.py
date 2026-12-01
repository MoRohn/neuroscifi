"""The owner's MCS setting of Wave 1 (docs/mcs/ARCHITECTURE.md 15): `mcs_observe`, False (the default) or True. It is
validated like every other setting, a damaged saved value reads as off and is named by the status path, every change
is logged with who made it, a restore and a rewrite carry the live value (never looser: off is the cautious value),
and nothing else of MCS can be set yet: `mcs_plasticity` (with "apply", Wave 5) is Wave 4's."""
from contextlib import closing
from dataclasses import asdict
import io
import json
import sqlite3

import pytest

from neuroscifi import archive, setup_cli
from neuroscifi.instance import checkpoints, store
from neuroscifi.instance.errors import ValidationError
from neuroscifi.mcs import contracts
from neuroscifi.voice import transcripts

T0 = 1_800_000_000.0


@pytest.fixture
def individual(tmp_path):
    path = tmp_path / "individual.sqlite"
    db = store.create(path, T0)
    try:
        yield db, path
    finally:
        db.close()


def saved(db, **values):
    """Write values into the saved settings row as a hand edit or damage would (no check)."""
    raw = json.loads(store._meta(db, "config")) | values
    db.execute("UPDATE meta SET value=? WHERE key='config'", (json.dumps(raw),))


def test_the_setting_is_off_by_default_and_named_by_the_contracts():
    assert contracts.OBSERVE_SETTING == "mcs_observe"
    assert store.InstanceConfig().mcs_observe is False
    assert store.valid_setting("mcs_observe", True) and store.valid_setting("mcs_observe", False)
    assert "mcs_observe" not in __import__("inspect").getsource(setup_cli)     # `nsf setup` never turns it on


@pytest.mark.parametrize("value", ["yes", "true", 1, 0, None, [], {}, 1.0, "on"])
def test_only_true_or_false_is_accepted_and_nothing_is_written_otherwise(individual, value):
    db, _ = individual
    version = store.state_version(db)
    with pytest.raises(ValidationError, match="mcs_observe"):
        store.set_config(db, {"mcs_observe": value}, T0)
    assert store.state_version(db) == version and store.config(db).mcs_observe is False
    assert store.last_setting_change(db, "mcs_observe") is None


def test_every_change_is_logged_with_who_made_it(individual):
    db, _ = individual
    out = store.set_config(db, {"mcs_observe": True}, T0 + 1, by="owner:mcs")
    assert out["changed"] == ["mcs_observe"] and store.config(db).mcs_observe is True
    assert store.last_setting_change(db, "mcs_observe") == {"from": False, "to": True, "by": "owner:mcs",
                                                            "state_version": store.state_version(db)}
    store.set_config(db, {"mcs_observe": False}, T0 + 2)
    rows = db.execute("SELECT requested_at, effects FROM deletion_log WHERE target_kind=? AND target_id=? "
                      "ORDER BY id", (store.SETTING_KIND, "mcs_observe")).fetchall()
    assert [(at, json.loads(e)["to"]) for at, e in rows] == [(T0 + 1, True), (T0 + 2, False)]
    assert "by" not in json.loads(rows[-1][1])


@pytest.mark.parametrize("damaged", ["yes", 1, "true", None, [True], {"on": True}])
def test_a_damaged_saved_value_reads_as_off_and_the_status_path_names_it(individual, damaged):
    db, _ = individual
    saved(db, mcs_observe=damaged)
    assert store.config(db).mcs_observe is False
    problems = [p for p in store.setting_problems(db) if "mcs_observe" in p]
    assert len(problems) == 1 and "stays off" in problems[0] and repr(damaged) in problems[0]
    assert "comes with the MCS commands" in problems[0]
    store.set_config(db, {"mcs_observe": False}, T0 + 1)               # setting it again repairs the row
    assert [p for p in store.setting_problems(db) if "mcs_observe" in p] == []
    assert json.loads(store._meta(db, "config"))["mcs_observe"] is False


def test_a_file_saved_before_the_setting_existed_reads_it_as_off(individual):
    db, _ = individual
    raw = json.loads(store._meta(db, "config"))
    raw.pop("mcs_observe")
    db.execute("UPDATE meta SET value=? WHERE key='config'", (json.dumps(raw),))
    assert store.config(db).mcs_observe is False and store.setting_problems(db) == []


@pytest.mark.parametrize("mode", list(contracts.PLASTICITY_MODES) + ["observe"])
def test_no_plasticity_mode_can_be_set_in_wave_1_and_apply_least_of_all(individual, mode):
    """contracts.PLASTICITY_MODES holds "apply", accepted from Wave 5 only; `mcs_plasticity` itself is Wave 4's
    setting (ARCHITECTURE 15, 19.3 lane 4-C), so in Wave 1 every value of it is refused and nothing is written."""
    db, _ = individual
    assert "apply" in contracts.PLASTICITY_MODES
    with pytest.raises(ValidationError, match="cannot be changed"):
        store.set_config(db, {"mcs_plasticity": mode}, T0)
    assert "mcs_plasticity" not in asdict(store.config(db))
    saved(db, mcs_plasticity="apply")                                   # a hand-edited row changes nothing either
    assert "mcs_plasticity" not in asdict(store.config(db))


@pytest.mark.parametrize("live, archived", [(True, False), (False, True)])
def test_a_restore_carries_the_live_value_with_who_set_it(individual, tmp_path, live, archived):
    db, path = individual
    store.set_config(db, {"mcs_observe": archived}, T0 + 1)
    archive_row = checkpoints.create(db, path, tmp_path / "cps", T0 + 2)
    store.set_config(db, {"mcs_observe": live}, T0 + 3, by="owner:mcs")
    out = checkpoints.restore(db, archive_row["id"], tmp_path / "restored.sqlite", T0 + 4)
    assert out["settings_carried"]["mcs_observe"] == {"from": archived, "to": live}
    with closing(store.open_existing(tmp_path / "restored.sqlite")) as copy:
        assert store.config(copy).mcs_observe is live
        last = store.last_setting_change(copy, "mcs_observe")
        assert last["to"] is live and last["by"] == "owner:mcs" and last["carried_by_restore"] is True


@pytest.mark.parametrize("damaged", ["yes", 1, None])
def test_a_damaged_live_value_carries_off_never_on(individual, tmp_path, damaged):
    db, path = individual
    store.set_config(db, {"mcs_observe": True}, T0 + 1)
    archive_row = checkpoints.create(db, path, tmp_path / "cps", T0 + 2)
    saved(db, mcs_observe=damaged)
    out = checkpoints.restore(db, archive_row["id"], tmp_path / "restored.sqlite", T0 + 4)
    assert out["settings_carried"]["mcs_observe"] == {"from": True, "to": False}
    assert any("mcs_observe" in w and "off was carried" in w for w in out["settings_warnings"])
    with closing(store.open_existing(tmp_path / "restored.sqlite")) as copy:
        assert store.config(copy).mcs_observe is False


def test_a_rewrite_carries_the_live_value(individual, tmp_path):
    db, path = individual
    sid = transcripts.start_session(db, "owner", "console:x", "voice_text", T0)
    transcripts.upsert(db, sid, "u1", speaker="user", source="asr", status="final", text="forget me", now=T0 + 1)
    made = checkpoints.create(db, path, tmp_path / "cps", T0 + 2)
    store.set_config(db, {"mcs_observe": True}, T0 + 3, by="owner:mcs")
    from neuroscifi.instance import governance
    governance.forget_voice_session(db, sid, T0 + 4)
    done = checkpoints.rewrite_stale(db, T0 + 5)
    assert [r["id"] for r in done["rewritten"]] == [made["id"]] and done["not_rewritten"] == []
    assert checkpoints.listing(db)[0]["status"] == "valid"
    out = io.BytesIO()
    with open(checkpoints.listing(db)[0]["path"], "rb") as handle:
        archive.unpack(handle, out)
    (tmp_path / "rewritten.sqlite").write_bytes(out.getvalue())
    with closing(sqlite3.connect(tmp_path / "rewritten.sqlite")) as copy:
        assert json.loads(copy.execute("SELECT value FROM meta WHERE key='config'").fetchone()[0])["mcs_observe"] \
            is True

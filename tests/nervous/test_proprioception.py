"""What the self-description and the internal-state record say of actions (NERVOUS SPEC 16.2; lane N7): nothing while
no grant is in force (the records are byte-identical to the ones built without the nervous package), and, while one
is, only what the stored rows hold: `can.act`, `doing.acting`, `can.limits.actions`, `internal_state.fields.nervous`
(numbers only)."""
from contextlib import closing
import json
import sqlite3

import pytest

from neuroscifi import internal_state, self_description as sd
from neuroscifi.instance import store
from neuroscifi.nervous import grants, vocab
from neuroscifi.resources import monitor
from neuroscifi.webcortex import state

import nervous_rowkit as kit

T0 = 1_800_000_000.0
NOW = T0 + 120
SAMPLE = {"at": T0, "level": "normal", "reasons": [], "memory": {"available_bytes": 8 << 30, "total_bytes": 16 << 30},
          "load": None, "gpu": None, "containers": None, "thresholds": monitor.thresholds(16 << 30)}


@pytest.fixture
def individual(tmp_path, monkeypatch):
    """An individual with web access on; the host's memory reading held still, so two builds can be compared."""
    monkeypatch.setattr(monitor, "sample", lambda *a, **k: json.loads(json.dumps(SAMPLE)))
    path = tmp_path / "i.sqlite"
    with closing(store.create(path, T0)) as db:
        state.set_config(db, {"enabled": True}, T0)
    notes = tmp_path / "Notes"
    notes.mkdir()
    db = store.connect(path)
    yield db, path, notes
    db.close()


def grant(db, notes, **kw):
    spec = {"environment": "files", "scope_kind": "path_prefix", "scope_value": str(notes), "risk_max": "persistent"}
    return grants.grant(db, spec | kw, T0 + 1, by="owner_cli")


def records(db, path):
    """Every record the seams reach, as canonical JSON: the owner's and the agent's self-description (with the
    internal-state record inside the owner's) and the internal-state record itself."""
    out = {scope: sd.build(db, path, NOW, scope=scope) for scope in ("owner", "agent")}
    out["internal_state"] = internal_state.snapshot(db, str(path), NOW, staleness=False)
    return json.dumps(out, sort_keys=True, default=str)


def without_the_seams(db, path, monkeypatch):
    """The records as the code before the nervous package built them: every seam answers 'nothing to say'."""
    with monkeypatch.context() as m:
        m.setattr(sd, "_act", lambda db, now: None)
        m.setattr(sd, "_acting", lambda db, now: None)
        m.setattr(sd, "_actions_limit", lambda db, now: None)
        m.setattr(internal_state, "_nervous", lambda db, now: None)
        return records(db, path)


def drop_the_nervous_tables(path):
    with closing(sqlite3.connect(path)) as raw:
        for (trigger,) in raw.execute("SELECT name FROM sqlite_master WHERE type='trigger' AND sql LIKE "
                                      "'%nervous\\_%' ESCAPE '\\'").fetchall():
            raw.execute(f"DROP TRIGGER {trigger}")
        for (table,) in raw.execute("SELECT name FROM sqlite_master WHERE type='table' AND name LIKE "
                                    "'nervous\\_%' ESCAPE '\\'").fetchall():
            raw.execute(f"DROP TABLE {table}")
        raw.commit()


def test_absent_without_grant_is_identical(individual, monkeypatch):
    """With every nervous table empty, the records equal the ones built with the seams switched off; so they do with
    the nervous tables gone (a file before migration 29), with a grant revoked, and with the stop switch on and no
    grant: no new field appears, and no field changes."""
    db, path, notes = individual
    before = without_the_seams(db, path, monkeypatch)
    assert records(db, path) == before
    assert '"act"' not in before and '"acting"' not in before and '"nervous"' not in before
    gid = grant(db, notes)
    grants.revoke(db, gid, T0 + 2, by="owner_cli")
    assert records(db, path) == without_the_seams(db, path, monkeypatch)
    from neuroscifi.nervous import cli as nervous_cli
    nervous_cli.stop(db, T0 + 3)
    assert records(db, path) == without_the_seams(db, path, monkeypatch)
    db.close()
    drop_the_nervous_tables(path)
    db = store.connect(path)
    try:
        assert records(db, path) == without_the_seams(db, path, monkeypatch)
    finally:
        db.close()


def test_absent_with_an_expired_grant(individual, monkeypatch):
    db, path, notes = individual
    grants.grant(db, {"environment": "files", "scope_kind": "path_prefix", "scope_value": str(notes),
                      "risk_max": "observe", "expires_at": T0 + 60}, T0 + 1, by="owner_cli")
    assert records(db, path) == without_the_seams(db, path, monkeypatch)


def test_present_with_grant(individual):
    db, path, notes = individual
    gid = grant(db, notes)
    record = sd.build(db, path, NOW)
    act = record["can"]["act"]
    assert set(act) == {"value", "source", "at", "age_seconds"} and act["at"] == NOW
    value = act["value"]
    assert value["environments"] == [{"kind": "files", "name": "Notes", "up_to": vocab.RISK_WORDS["persistent"],
                                      "grant": gid, "device": "home",
                                      "budget": {"tasks_per_day": 50, "operations_per_day": 1000,
                                                 "outward_per_day": 0},
                                      "used_today": {"tasks": 0, "operations": 0, "outward": 0}, "expires_at": None}]
    assert value["levels"] == {} and value["reliability"] == {}
    assert value["skills"] == {"active": 0, "eligible": 0, "proposed": 0} and value["devices"] == 0
    assert value["halted"] is False and value["problem"] is None
    assert "acting" not in record["doing"]             # no action task queued or acting
    assert "actions" not in record["can"]["limits"]    # web access is on
    kit.two_tasks(db, gid, T0 + 2)
    kit.task(db, "33333333-3333-4333-8333-333333333333", status="queued", at=T0 + 100)
    record = sd.build(db, path, NOW)
    value = record["can"]["act"]["value"]
    assert value["environments"][0]["used_today"] == {"tasks": 1, "operations": 2, "outward": 0}
    assert value["levels"] == {"files": ["cli"]}
    assert value["reliability"] == {"files": {"cli": {"operations": 2, "passed": 2.0, "failed": 0.0}}}
    assert record["doing"]["acting"]["value"] == 1
    assert record["doing"]["tasks"]["value"]["queued"] == 1          # the action task is a task like any other
    state.set_config(db, {"enabled": False}, NOW)
    record = sd.build(db, path, NOW)
    assert record["can"]["limits"]["actions"]["value"] == "actions need the web switch on"
    check = sd.consistency(db, path, record, NOW)
    assert check["comparable"] and not check["mismatches"], check


def test_agent_scope_names_no_absolute_path_and_family_scope_nothing(individual):
    db, path, notes = individual
    grant(db, notes)
    agent = json.dumps(sd.build(db, path, NOW, scope="agent"))
    assert '"act"' in agent and str(notes) not in agent
    family = json.dumps(sd.build(db, path, NOW, scope="family", family="f" * 16))
    assert '"act"' not in family and '"acting"' not in family


def test_a_damaged_settings_row_shows_its_word_without_a_grant(individual):
    db, path, _ = individual
    with store.write(db):
        db.execute("INSERT INTO meta(key, value) VALUES('nervous', '{not json')")
    value = sd.build(db, path, NOW)["can"]["act"]["value"]
    assert value["problem"] == "unreadable" and value["environments"] == []
    assert "nervous" not in internal_state.snapshot(db, str(path), NOW)["fields"]   # numbers need a grant


def test_internal_state_numbers_only(individual):
    db, path, notes = individual
    gid = grant(db, notes)
    fields = internal_state.snapshot(db, str(path), NOW)["fields"]
    assert fields["nervous"]["value"] == {"grants": 1, "act_tasks_today": 0, "operations_today": 0,
                                          "verified_step_rate_50": None, "skills_active": 0, "devices": 0}
    kit.two_tasks(db, gid, T0 + 2)
    value = internal_state.snapshot(db, str(path), NOW)["fields"]["nervous"]["value"]
    assert value == {"grants": 1, "act_tasks_today": 2, "operations_today": 2, "verified_step_rate_50": 1.0,
                     "skills_active": 0, "devices": 0}
    assert all(v is None or (isinstance(v, (int, float)) and not isinstance(v, bool)) for v in value.values())
    record = sd.build(db, path, NOW)
    assert record["internal_state"]["value"]["fields"]["nervous"]["value"] == value

"""The one read function behind every MCS surface (mcs/status.py; docs/mcs/ARCHITECTURE.md 15, "Status") and the
`development` section of the self-description record: owner scope plain sentences first, then the setting and per
family n and score with intervals; agent scope (MCP self_status) counts only; family scope (Pocket) nothing. Privacy
by searching whole outputs for planted names and digests; the guard; and section 13 for this lane: with MCS off and no
MCS row, the self-description built by this tree differs from the one built by the pinned commit's
self_description.py (read from git, run against this tree) only by the new section, the family record not at all,
and the plain sentences (voice, the console's plain-words panel) not at all."""
import importlib.util
import json
from pathlib import Path
import subprocess
import time
import types

import pytest

from neuroscifi import self_description
from neuroscifi.instance import store
from neuroscifi.mcs import contracts, ledger, lineage, status
from neuroscifi.resources import monitor
from neuroscifi.webcortex import mcp
from _ledger_world import CAMERA, PARTNER, T0
from _surface_world import EPOCH, STATES, stage

ROOT = Path(__file__).resolve().parents[2]
BASELINE = "1c8d7db"            # the commit lane 1-C started from: self_description.py without the MCS section
FAMILY = "f" * 16


@pytest.fixture(scope="module")
def worlds(tmp_path_factory):
    where = tmp_path_factory.mktemp("worlds")
    out = {}
    for state in STATES:
        path = where / f"{state}.sqlite"
        out[state] = (path, stage(state, path))
    return out


def _secrets(db):
    """Every name and every digest an MCS output outside the owner scope must not carry."""
    found = {PARTNER, CAMERA, EPOCH}
    for (epoch,) in db.execute("SELECT name FROM epochs"):
        found |= {epoch, lineage.digest(db, epoch)}
        for channel, root in db.execute("SELECT DISTINCT channel, root FROM evidence WHERE epoch=? AND channel IN "
                                        "('camera','word')", (epoch,)):
            found |= {root, lineage.digest(db, epoch, channel, root)}
    if lineage.present(db):
        for pid, scope, epoch in db.execute("SELECT id, scope_digest, epoch_digest FROM mcs_predictions"):
            found |= {pid, epoch} | ({scope} if scope else set())
    return found


# ---- the scopes -----------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("state", STATES)
def test_the_owner_section_leads_with_plain_sentences_and_never_a_made_up_figure(worlds, state):
    path, now = worlds[state]
    with store.connect(path) as db:
        out = status.section(db, path, now, "owner")
    assert out["summary"][0].startswith("NeuroSciFi ")
    # Wave 4 (section 15): holds, deficiencies, proposals by state and profiles in force, as counts; none here
    assert out["plasticity"] == out["plasticity"] | {"mode": "off", "promoted": False, "holds": [], "deficiencies": 0,
                                                     "proposals": {}, "waiting_for_you": 0, "in_force": 0}
    assert status.MEASURES_ONLY in out["summary"]
    for family, entry in out["families"].items():
        if entry["n"] < contracts.MIN_OUTCOMES:
            assert entry["status"] == contracts.NOT_ENOUGH and "score" not in entry and "successes" not in entry
            assert entry["needed"] == contracts.MIN_OUTCOMES - entry["n"]
        else:
            assert state == "rich" and entry["score"]["n"] == entry["n"] and len(entry["score"]["interval"]) == 2
    assert set(out) == {"summary", "settings", "families", "waiting", "settled_by_the_system_itself", "missing",
                        "cleanup", "readings_kept", "min_outcomes", "plasticity"}         # no overall number anywhere


def test_the_agent_section_is_counts_only_and_the_family_section_is_nothing(worlds):
    path, now = worlds["rich"]
    with store.connect(path) as db:
        agent = status.section(db, path, now, "agent")
        owner = status.section(db, path, now, "owner")
        assert status.section(db, path, now, "family") is None
        with pytest.raises(ValueError):
            status.section(db, path, now, "pocket")
    assert agent == {"settled": {f: owner["families"][f]["n"] for f in ("reading.next", "change.alarm", "epoch.match")},
                     "settled_by_the_system_itself": {"retest.still_holds": 2, "hypothesis": 1}}
    assert all(isinstance(n, int) for part in agent.values() for n in part.values())


@pytest.mark.parametrize("state", ["sparse", "rich"])
def test_no_name_and_no_digest_leaves_the_owner_scope(worlds, state):
    path, now = worlds[state]
    with store.connect(path) as db:
        secrets = _secrets(db)
        agent = self_description.build(db, path, now, scope="agent")
        family = self_description.build(db, path, now, scope="family", family=FAMILY)
        section = json.dumps(status.section(db, path, now, "agent"))
    assert len(secrets) > 5
    development = json.dumps(agent["development"])
    for secret in secrets:
        assert secret not in development and secret not in section, secret
    assert "development" not in family
    whole = json.dumps(family)
    for secret in secrets:
        assert secret not in whole, secret
    assert "reading.next:" not in development and contracts.PREDICTION_ID_PREFIX not in development


# ---- the record ---------------------------------------------------------------------------------------------------

def test_the_record_carries_the_section_in_its_own_read_transaction(worlds):
    path, now = worlds["sparse"]
    with store.connect(path) as db:
        version, changes = store.state_version(db), db.total_changes
        record = self_description.build(db, path, now, development=True)
        assert (db.total_changes, store.state_version(db), db.in_transaction) == (changes, version, False)
        assert record["development"]["value"] == status.section(db, path, now, "owner")
    field = record["development"]
    assert field["source"].startswith("mcs.status.section") and field["at"] == now and "error" not in field
    assert self_description.SCHEMA == "nsf.self-description/1" == record["schema"]


def test_a_failure_in_mcs_is_one_field_and_never_the_record(worlds, monkeypatch):
    path, now = worlds["rich"]
    with store.connect(path) as db:
        whole = self_description.build(db, path, now, development=True)

        def boom(*args, **kwargs):
            raise RuntimeError("MCS is broken")
        monkeypatch.setattr(status, "section", boom)
        broken = self_description.build(db, path, now, development=True)
        agent = self_description.build(db, path, now, scope="agent")
    assert broken["development"] == {"value": None, "source": "mcs.status.section", "at": None, "age_seconds": None,
                                     "error": "this part could not be read (RuntimeError)"}
    assert agent["development"]["error"] == "this part could not be read (RuntimeError)"
    assert _steady(broken) == _steady(whole)


# ---- section 13 for this lane: what changes in existing outputs, and nothing else -----------------------------------

@pytest.fixture(scope="module")
def baseline():
    """The pinned commit's self_description.py, run against this tree's other modules."""
    source = subprocess.run(["git", "-C", str(ROOT), "show", f"{BASELINE}:src/neuroscifi/self_description.py"],
                            capture_output=True, text=True, check=True, timeout=60).stdout
    assert "mcs.status" not in source and '"development"' not in source
    spec = importlib.util.spec_from_loader("neuroscifi._self_description_baseline", loader=None)
    module = importlib.util.module_from_spec(spec)
    module.__package__ = "neuroscifi"
    exec(compile(source, f"{BASELINE}:self_description.py", "exec"), module.__dict__)
    return module


# The fields that carry the time of a host measurement (resources.status), which two builds a moment apart differ in.
MEASURED = ("resources", "can.limits.background_research", "internal_state.value.fields.memory")


def _steady(record):
    """The record without `development` and without the times of the host measurements in MEASURED."""
    out = json.loads(json.dumps({k: v for k, v in record.items() if k != "development"}))
    for dotted in MEASURED:
        node = out
        for part in dotted.split("."):
            node = node.get(part) if isinstance(node, dict) else None
        if isinstance(node, dict):
            node.pop("at", None)
            node.pop("age_seconds", None)
    return out


def _canonical(record):
    return json.dumps(_steady(record), sort_keys=True, allow_nan=False)


@pytest.mark.parametrize("state", STATES)
def test_the_record_gains_one_section_and_nothing_else_changes(worlds, baseline, state, monkeypatch):
    """S1 (empty, three: MCS off, no MCS row) and S2 (sparse, rich: observation on, rows written)."""
    path, now = worlds[state]
    clock = types.SimpleNamespace(time=lambda: now - 1.0, monotonic=time.monotonic, sleep=time.sleep)
    monkeypatch.setattr(monitor, "time", clock)                  # every host measurement is taken at one time
    monitor.clear_cache()
    with store.connect(path) as db:
        s1 = state in ("empty", "three")
        assert store.config(db).mcs_observe is not s1
        assert (db.execute("SELECT count(*) FROM mcs_predictions").fetchone()[0] == 0) is s1
        old = json.dumps(baseline.build(db, path, now), sort_keys=True)
        for asked in ({}, {"development": False}):          # the owner's record as the console, voice, `nsf self
            plain = self_description.build(db, path, now, **asked)   # --short` and the harnesses build it
            assert json.dumps(plain, sort_keys=True) == old, asked   # byte for byte what 1c8d7db built
        for scope, asked in (("owner", {"development": True}), ("agent", {})):
            new = self_description.build(db, path, now, scope=scope, **asked)
            old = baseline.build(db, path, now, scope=scope)
            assert "development" in new and "development" not in old
            assert _canonical(new) == _canonical(old)
            assert self_description.short(new) == baseline.short(old)            # voice and the plain-words panel
        new = self_description.build(db, path, now, scope="family", family=FAMILY)
        old = baseline.build(db, path, now, scope="family", family=FAMILY)
        assert "development" not in new                                           # Pocket: nothing new
        assert json.dumps(new, sort_keys=True) == json.dumps(old, sort_keys=True)  # byte for byte
        assert self_description.short(new) == baseline.short(old)


def test_the_mcp_tools_are_still_the_six(baseline):
    assert [t["name"] for t in mcp._tools()] == ["web_search", "web_research", "web_task", "web_evidence",
                                                 "web_knowledge", "self_status"]


def test_only_a_caller_that_shows_the_section_pays_for_it(worlds, monkeypatch):
    """The owner's record is built without the section unless asked (`nsf self`); the agent's carries its counts
    (MCP self_status shows them); a family's never. status.section is not called where nothing shows it."""
    path, now = worlds["rich"]
    calls = []
    real = status.section
    monkeypatch.setattr(status, "section", lambda *a, **k: calls.append(a[3]) or real(*a, **k))
    with store.connect(path) as db:
        for kwargs in ({}, {"development": False}, {"scope": "family", "family": FAMILY},
                       {"scope": "family", "family": FAMILY, "development": True}, {"scope": "agent", "development": False}):
            record = self_description.build(db, path, now, **kwargs)
            assert "development" not in record, kwargs
            self_description.short(record)
        assert calls == []
        assert "development" in self_description.build(db, path, now, development=True)
        assert "development" in self_description.build(db, path, now, scope="agent")
    assert calls == ["owner", "agent"]


def test_counts_need_no_record_and_agree_with_the_records(worlds, monkeypatch):
    path, now = worlds["rich"]
    with store.connect(path) as db:
        owner = status.section(db, path, now, "owner")
        monkeypatch.setattr(ledger, "settled", lambda *a, **k: pytest.fail("the agent's counts built a record"))
        agent = status.section(db, path, now, "agent")
    assert agent["settled"] == {f: owner["families"][f]["n"] for f in agent["settled"]}
    assert agent["settled_by_the_system_itself"] == {f: v["n"] for f, v in owner["settled_by_the_system_itself"].items()}


HEAD = ("3 readings of a camera or word partner have passed their lifetime, and no clean-up has removed anything yet, "
        "so these figures still count them. The next clean-up (`nsf sweep`, or any `nsf` command that changes the "
        "individual) ")
GONE = ("For each reading that goes, the change alarms of its epoch go with it, answered or not, and so does every "
        "earlier-setup question on record, so these figures will then be lower.")


def test_readings_past_their_lifetime_are_said_until_the_clean_up(tmp_path):
    """The read-only views never sweep: the view says how many readings passed their lifetime since the last clean-up,
    and what the next one does with them. Consolidation on (the default): it keeps them, so they still count, and
    after it the sentence is gone and the figures are the same."""
    from neuroscifi.instance import governance
    path = tmp_path / "old.sqlite"
    stage("three", path)
    later = T0 + 30 * 86_400                     # the default lifetime is 7 days
    with store.connect(path) as db:
        before = status.section(db, path, later, "owner")
        assert before["cleanup"] == {"past_lifetime": 3, "kept": 3, "why_not_kept": None, "last_cleanup_at": None}
        assert HEAD + "keeps them as consolidated readings, so them still count." not in before["summary"]
        assert HEAD + "keeps them as consolidated readings, so they still count." in before["summary"]
        assert status.section(db, path, T0 + 10, "owner")["cleanup"]["past_lifetime"] == 0
        governance.sweep(db, later)
        after = status.section(db, path, later, "owner")
    assert after["cleanup"] == {"past_lifetime": 0, "kept": 0, "why_not_kept": None, "last_cleanup_at": later}
    assert not any("as of the last clean-up" in line for line in after["summary"])
    assert after["families"]["reading.next"]["n"] == before["families"]["reading.next"]["n"] == 3   # consolidated


def _three(path, **config):
    from neuroscifi.instance import evidence
    from _ledger_world import World, create
    db = create(path, observe=True, **config)
    w = World(db)
    evidence.start_epoch(db, "desk", T0)
    for root, value in (("cam-a", 1), ("cam-a", 1), ("cam-b", 0)):
        w.add("desk", "camera", root, value)
    return db


def test_with_consolidation_off_the_clean_up_removes_them_and_the_view_says_so(tmp_path):
    from neuroscifi.instance import governance
    db = _three(tmp_path / "off.sqlite", consolidation=False)
    later = T0 + 30 * 86_400
    try:
        before = status.section(db, None, later, "owner")
        assert before["cleanup"] == {"past_lifetime": 3, "kept": 0, "why_not_kept": "consolidation_off",
                                    "last_cleanup_at": None}
        assert (HEAD + "removes them, because readings are not kept after they expire on this individual. " + GONE
                ) in before["summary"]
        assert before["families"]["reading.next"]["n"] == 3
        governance.sweep(db, later)
        after = status.section(db, None, later, "owner")
    finally:
        db.close()
    assert after["families"]["reading.next"]["n"] == 0 and after["cleanup"]["past_lifetime"] == 0   # as it said


def test_at_the_limit_the_clean_up_keeps_some_and_the_view_says_which(tmp_path):
    db = _three(tmp_path / "full.sqlite", max_consolidated_rows=1)
    try:
        out = status.section(db, None, T0 + 30 * 86_400, "owner")
    finally:
        db.close()
    assert out["cleanup"] == {"past_lifetime": 3, "kept": 1, "why_not_kept": "limit_reached",
                             "last_cleanup_at": None}
    assert (HEAD + "keeps 1 of them and removes the other 2, because the limit on kept readings is reached. " + GONE
            ) in out["summary"]


def test_memory_only_events_are_not_counted_as_readings_waiting_for_the_clean_up(tmp_path):
    from neuroscifi.instance import evidence
    db = _three(tmp_path / "memory.sqlite")
    try:
        evidence.observe(db, {"id": "m1", "epoch": "desk", "channel": "camera", "action": 0, "bit": 1, "root": "cam-c",
                              "consent": "memory_only"}, T0 + 9)
        out = status.section(db, None, T0 + 30 * 86_400, "owner")
    finally:
        db.close()
    assert out["cleanup"] == {"past_lifetime": 3, "kept": 3, "why_not_kept": None, "last_cleanup_at": None}
    assert HEAD + "keeps them as consolidated readings, so they still count." in out["summary"]


def test_at_the_limit_with_no_room_left_the_reason_is_the_limit(tmp_path):
    from neuroscifi.instance import evidence, governance
    db = _three(tmp_path / "noroom.sqlite", max_consolidated_rows=1)
    try:
        evidence.observe(db, {"id": "early", "epoch": "desk", "channel": "word", "action": 0, "bit": 0, "root": "w"},
                         T0 - 9 * 86_400)
        governance.sweep(db, T0)                           # the one early reading takes the only room
        assert store.consolidation_room(db) == 0
        out = status.section(db, None, T0 + 30 * 86_400, "owner")
    finally:
        db.close()
    assert out["cleanup"]["kept"] == 0 and out["cleanup"]["why_not_kept"] == "limit_reached"
    assert out["cleanup"]["last_cleanup_at"] == T0
    sentence = next(line for line in out["summary"] if "as of the last clean-up" in line)
    assert "removes them, because the limit on kept readings is reached. " + GONE in sentence
    assert "not kept after they expire on this individual" not in sentence


def test_float_noise_around_0_and_1_prints_as_exactly_0_and_1():
    assert [status.num(v) for v in (1e-17, -1e-17, 1 - 1e-15, 1 + 1e-15, 1e-9)] == ["0", "0", "1", "1",
                                                                                    "less than 0.01"]
    assert status.interval({"interval": [5e-18, 0.4659]}) == "90% interval 0 to 0.47"

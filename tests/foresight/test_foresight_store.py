"""Foresight's store (PREDICTIVE spec 1.2, AM1, AM10): schema 38's words equal the modules', a decision is committed
before it is resolved and resolved once, a replay with the learned contribution disabled reproduces the unlearned
choice, versions move candidate -> shadow -> adopted and roll back, the record survives a restart, a forget of a task
takes its decisions and leaves the numbers (live and in a restored copy), a correction stays in its scope, and the
shared scope holds words and counts only."""
import json
import sqlite3

import pytest

from neuroscifi.foresight import config, learn, relations, select, store
from neuroscifi.foresight.relations import cues
from neuroscifi.instance import checkpoints, governance, schema
from neuroscifi.instance import store as instance_store
from neuroscifi.instance.errors import Conflict, NotFound, ValidationError

import synthetic
from synthetic import T0

ACK = cues("acknowledged_only")
TASK, OTHER = "11111111-2222-3333-4444-555555555555", "99999999-2222-3333-4444-555555555555"
EPISODE = "ne_" + "a" * 32
SCOPE, ELSEWHERE = synthetic.scope("records"), synthetic.scope("mail")


@pytest.fixture
def individual(tmp_path):
    path = tmp_path / "i.sqlite"
    db = instance_store.create(path, T0)
    try:
        yield db, path
    finally:
        db.close()


def _task(db, task_id, mode="act"):
    with instance_store.write(db):
        db.execute("INSERT INTO web_tasks(id, objective, mode, status, origin, created_at, updated_at) "
                   "VALUES(?, 'rename a.txt to b.txt', ?, 'completed', 'cli', ?, ?)", (task_id, mode, T0, T0))


def _source(db, task_id, url):
    with instance_store.write(db):
        return db.execute("INSERT INTO web_sources(task_id, url, canonical_url, domain, kind, retrieved_at, "
                          "retrieval_mode, created_at) VALUES(?,?,?,?,'page',?,'live',?)",
                          (task_id, url, url, url.split("/")[2], T0, T0)).lastrowid


def _episode(db, episode, task_id):
    with instance_store.write(db):
        db.execute("INSERT INTO nervous_episodes(id, task_id, origin, device, environment, env_class, intent_class, "
                   "verbs, objective_digest, ceiling, initial_digest, started_at) VALUES(?,?,'task','home','files',"
                   "?,?,'[\"organize\"]',?,'persistent',?,?)",
                   (episode, task_id, "0123456789abcdef", "0123456789abcdef", "0" * 64, "1" * 64, T0))


def _commit(db, **kw):
    args = synthetic.record(scope=SCOPE, cues=ACK, chosen="fresh_read", at=T0)["commit"] | kw
    return store.commit(db, **args)


# ---- the schema's words are the modules' --------------------------------------------------------------------------

def test_the_schema_writes_the_modules_words():
    assert schema.FORESIGHT_VERSION == 38 <= schema.SCHEMA_VERSION
    assert schema.MIGRATIONS[schema.FORESIGHT_VERSION - 1] is schema._MIGRATION_38
    assert schema.FORESIGHT_CUE_WORDS == relations.CUE_WORDS and schema.FORESIGHT_CHOICES == relations.CHOICES
    assert schema.FORESIGHT_EFFECTS == relations.EFFECTS and schema.FORESIGHT_RESOLUTIONS == relations.RESOLUTIONS
    assert schema.FORESIGHT_ATTRIBUTIONS == relations.ATTRIBUTIONS
    assert set(schema.FORESIGHT_SOURCES) == set(relations.OUTCOME_SOURCES)
    assert schema.FORESIGHT_POINTS == relations.DECISION_POINTS and schema.FORESIGHT_DOMAINS == relations.DOMAINS
    assert schema.FORESIGHT_ROUTES == relations.ROUTES and schema.FORESIGHT_ASSOC_KINDS == relations.ASSOC_KINDS
    assert schema.FORESIGHT_SHARED_KINDS == learn.SHARED_KINDS
    assert schema.FORESIGHT_FIXED_SCOPES == relations.FIXED_SCOPES
    assert schema.FORESIGHT_VERSION_STATES == store.VERSION_STATES
    assert schema.FORESIGHT_VERSION_MOVES == store.VERSION_MOVES and schema.FORESIGHT_DECIDERS == store.DECIDERS
    assert schema.FORESIGHT_REF_KINDS == store.REF_KINDS and schema.FORESIGHT_MODES == store.RECORD_MODES
    assert schema.FORESIGHT_MODES == config.MODES[1:]
    assert schema.FORESIGHT_CORRECTION_RULES == store.CORRECTION_RULES
    words = set(schema.FORESIGHT_JSON_WORDS)
    assert set(relations.CHANNELS) | {relations.ANY_CLASS} | set(select.REFLEX_STATES) | set(select.WHY) <= words
    assert set(store.CONTEXT_KEYS) | set(store.CONSEQUENCE_KEYS) | set(store.CONTRIBUTION_KEYS) <= words
    assert set(learn.SUMMARY_KEYS) | set(learn.ORDERS) <= words


# ---- the decision record ---------------------------------------------------------------------------------------------

def test_a_decision_is_committed_before_its_result_and_resolved_once(individual):
    db, _ = individual
    with pytest.raises(NotFound):
        store.resolve(db, store.new_id("decision"), resolution="supported", source="checker", now=T0)
    d = _commit(db, expected=("target_changed",), estimated_cost=0.1, why=("intuition_supported",),
                route="intuition")
    held = store.decision(db, d)
    assert held["resolved_at"] is None and held["expected"] == ["target_changed"] and held["cues"] == ACK
    with pytest.raises(sqlite3.IntegrityError, match="never rewritten"):
        with instance_store.write(db):
            db.execute("UPDATE foresight_decisions SET chosen='retry' WHERE id=?", (d,))
    store.resolve(db, d, resolution="contradicted", source="authoritative_read", attribution="environment_change",
                  observed=["contradiction_appeared"], unresolved=True, retries=1, seconds=12.5, now=T0 - 5)
    held = store.decision(db, d)
    assert held["resolved_at"] >= held["committed_at"] and held["consequence"] == {"retries": 1, "seconds": 12.5,
                                                                                   "unresolved": True}
    with pytest.raises(Conflict):
        store.resolve(db, d, resolution="supported", source="checker", now=T0 + 9)
    with pytest.raises(sqlite3.IntegrityError, match="resolved once"):
        with instance_store.write(db):
            db.execute("UPDATE foresight_decisions SET resolution='supported' WHERE id=?", (d,))
    with pytest.raises(ValidationError):
        store.resolve(db, _commit(db), resolution="supported", source="missing", now=T0)
    with pytest.raises(ValidationError):
        _commit(db, chosen="delete everything")
    with pytest.raises(sqlite3.IntegrityError, match="numbers, fixed words"):
        with instance_store.write(db):
            db.execute("UPDATE foresight_decisions SET contribution=? WHERE id=?",
                       (json.dumps({"note": "the owner's file"}), d))


def test_replay_with_the_learned_contribution_disabled_reproduces_the_unlearned_choice(individual):
    db, _ = individual
    allowed = ("retry", "fresh_read", "other_view", "ask", "finish")
    situation = synthetic.Situation(ACK, "other_view", p_unresolved=0.0, allowed=allowed, point="before_retry")
    worse = synthetic.Situation(ACK, "fresh_read", p_unresolved=1.0, retries=3, allowed=allowed, point="before_retry")
    synthetic.write(db, synthetic.stream(0, 40, [situation, worse], scope=SCOPE))
    out = learn.consolidate(db, T0 + 3000, budget=100)
    store.to_shadow(db, out["version"], T0 + 3001)
    store.adopt(db, out["version"], T0 + 3002)
    found = store.estimators(db, SCOPE)
    now = T0 + 3100
    learned = select.decide("before_retry", ACK, allowed, "fresh_read", world=found.world, critic=found.critic,
                            now=now, budget_remaining=5, verify_reserve=1)
    unlearned = select.decide("before_retry", ACK, allowed, "fresh_read", world=store.empty().world,
                              critic=store.empty().critic, now=now, budget_remaining=5, verify_reserve=1)
    assert (learned.route.kind, learned.choice) == ("intuition", "other_view") and unlearned.choice == "fresh_read"
    d = _commit(db, point="before_retry", allowed=allowed, chosen=learned.choice, existing="fresh_read", now=now,
                mode="active", budget_remaining=5.0, verify_reserve=1.0, route=learned.route.kind,
                why=learned.route.why, policy_version=found.version, evidence=found.assoc[:3])
    store.contribution(db, d, version=found.version, assoc=found.assoc[:3], mode="product", unlearned=unlearned.choice)
    assert store.replay(db, d, learned=True)["choice"] == "other_view"
    off = store.replay(db, d, learned=False)
    assert off["choice"] == unlearned.choice == store.decision(db, d)["contribution"]["unlearned"]
    assert off["version"] is None and off["route"] == "existing"
    with pytest.raises(Conflict):
        store.contribution(db, d, version=found.version, assoc=(), mode="shadow", unlearned="retry")


def test_the_record_survives_a_restart(individual):
    db, path = individual
    d = _commit(db)
    config.set_mode(db, "shadow")
    key = config.scope_key(db, "files", "/home/owner/work")
    db.close()
    again = instance_store.connect(path)
    try:
        assert store.decision(again, d)["chosen"] == "fresh_read" and config.mode(again) == "shadow"
        assert config.scope_key(again, "files", "/home/owner/work") == key
        store.resolve(again, d, resolution="supported", source="checker", observed=[], unresolved=False, now=T0 + 1)
        assert store.decision(again, d)["resolution"] == "supported"
    finally:
        again.close()


def test_the_mode_reads_off_unless_set_and_scope_keys_are_salted(individual, tmp_path):
    db, _ = individual
    assert config.mode(db) == "off"
    with instance_store.write(db):
        db.execute("INSERT INTO meta(key, value) VALUES(?, 'active')", (config.MODE_KEY,))      # damaged: not JSON
    assert config.mode(db) == "off"
    config.set_mode(db, "active")
    assert config.mode(db) == "active" and config.parse_mode('{"mode":"loud"}') == "off"
    with pytest.raises(ValidationError):
        config.set_mode(db, "on")
    k = config.scope_key(db, "files", "/srv/records")
    assert len(k) == 64 and k != config.scope_key(db, "files", "/srv/other") and k != config.scope_key(
        db, "service", "/srv/records")
    other = instance_store.create(tmp_path / "other.sqlite", T0)
    try:
        assert config.scope_key(other, "files", "/srv/records") != k                # a per-individual salt
    finally:
        other.close()
    assert config.research_scope(db, None) == relations.NO_PROJECT


# ---- versions --------------------------------------------------------------------------------------------------------

def test_the_version_lifecycle_and_rollback(individual):
    db, _ = individual
    situation = synthetic.Situation(ACK, "fresh_read")
    synthetic.write(db, synthetic.stream(1, 10, [situation], scope=SCOPE))
    first = learn.consolidate(db, T0 + 1000, budget=50)["version"]
    assert store.estimators(db, SCOPE).version is None                       # a candidate is never read
    store.to_shadow(db, first, T0 + 1001)
    assert store.estimators(db, SCOPE, which="shadow").version == first and store.current(db) is None
    store.adopt(db, first, T0 + 1002)
    synthetic.write(db, synthetic.stream(2, 10, [situation], scope=SCOPE, start=T0 + 2000))
    second = learn.consolidate(db, T0 + 3000, budget=50)["version"]
    assert store.version(db, second)["parent"] == first and store.version(db, second)["generation"] == 1
    with pytest.raises(Conflict):
        store.adopt(db, second, T0 + 3001)                                   # a candidate goes through shadow
    store.to_shadow(db, second, T0 + 3001)
    store.adopt(db, second, T0 + 3002)
    assert store.version(db, first)["state"] == "superseded" and store.version(db, second)["replaced"] == first
    assert store.rollback(db, T0 + 3003) == first
    assert store.current(db) == first and store.version(db, second)["state"] == "rolled_back"
    with pytest.raises(sqlite3.IntegrityError, match="does not move that way"):
        with instance_store.write(db):
            db.execute("UPDATE foresight_versions SET state='adopted' WHERE id=?", (second,))
    store.retire(db, second, T0 + 3004)
    assert store.assoc_rows(db, second, active=False) == [] and store.assoc_rows(db, first)
    with pytest.raises(Conflict):
        store.retire(db, first, T0 + 3005)                                   # roll the adopted one back first
    assert store.rollback(db, T0 + 3006) is None and store.estimators(db, SCOPE).version is None


def test_retiring_an_unadopted_candidate_releases_its_records(individual):
    db, _ = individual
    ids = synthetic.write(db, synthetic.stream(3, 6, [synthetic.Situation(ACK, "fresh_read")], scope=SCOPE))
    out = learn.consolidate(db, T0 + 1000, budget=50)
    assert {d["consolidated_in"] for d in map(lambda i: store.decision(db, i), ids)} == {out["version"]}
    store.retire(db, out["version"], T0 + 1001)
    assert len(store.decisions(db, pending=True)) == 6


# ---- forgetting --------------------------------------------------------------------------------------------------------

def _counts(db):
    return {t: db.execute(f"SELECT count(*) FROM {t}").fetchone()[0] for t in schema.FORESIGHT_TABLES}


def test_a_forgotten_task_takes_its_decisions_and_leaves_the_numbers_live_and_restored(individual, tmp_path):
    db, path = individual
    _task(db, TASK)
    _task(db, OTHER)
    gone = [_commit(db, refs=[("task", TASK)], now=T0 + i) for i in range(3)]
    kept = _commit(db, refs=[("task", OTHER)], now=T0 + 5)
    for d in gone + [kept]:
        store.resolve(db, d, resolution="supported", source="checker", observed=["target_changed"], unresolved=False,
                      now=T0 + 10)
    version = learn.consolidate(db, T0 + 20, budget=10)["version"]
    numbers = store.assoc_rows(db, version)
    archive = checkpoints.create(db, path, checkpoints.default_dir(path), T0 + 30)
    assert governance.forget_research(db, TASK, T0 + 40)["status"] != "absent"
    assert [d["id"] for d in store.decisions(db)] == [kept] and store.refs(db, kept) == [("task", OTHER)]
    assert _counts(db)["foresight_refs"] == 1 and store.assoc_rows(db, version) == numbers
    copy_path = tmp_path / "copy.sqlite"
    checkpoints.restore(db, archive["id"], copy_path, T0 + 50)
    copy = instance_store.connect(copy_path)
    try:
        assert [d["id"] for d in store.decisions(copy)] == [kept] and _counts(copy) == _counts(db)
        assert store.assoc_rows(copy, version) == numbers
    finally:
        copy.close()


def test_a_forgotten_source_or_episode_takes_the_decisions_naming_it(individual):
    db, _ = individual
    _task(db, TASK, mode="quick_lookup")
    _task(db, OTHER)
    _episode(db, EPISODE, OTHER)
    source = _source(db, TASK, "https://news.example.org/a")
    by_source = _commit(db, domain="research", point="reading_order", allowed=("seek_separating_observation",
                                                                                "finish"),
                        chosen="seek_separating_observation", existing="finish", refs=[("source", str(source))],
                        observations=[f"source:{source}"], scope=relations.NO_PROJECT)
    by_episode = _commit(db, refs=[("episode", EPISODE)])
    with pytest.raises(sqlite3.IntegrityError, match="names only what this individual holds"):
        _commit(db, refs=[("task", "12345678-2222-3333-4444-555555555555")])
    with instance_store.write(db):
        db.execute("DELETE FROM web_sources WHERE id=?", (source,))
    assert store.decision(db, by_source) is None and store.decision(db, by_episode) is not None
    assert governance.forget_research(db, OTHER, T0 + 10)["status"] != "absent"         # the episode goes with it
    assert store.decision(db, by_episode) is None and _counts(db)["foresight_refs"] == 0


def test_a_correction_stays_in_its_scope_survives_restart_and_goes_with_its_scope(individual):
    db, path = individual
    first = store.record_correction(db, SCOPE, "authoritative_view", "primary", T0)
    second = store.record_correction(db, SCOPE, "authoritative_view", "records.internal:8443", T0 + 1)
    store.record_correction(db, ELSEWHERE, "authoritative_view", "mirror", T0 + 2)
    assert [c["id"] for c in store.corrections(db, SCOPE)] == [second]
    assert [c["value"] for c in store.corrections(db, ELSEWHERE)] == ["mirror"]
    assert {c["id"]: c["state"] for c in store.corrections(db, SCOPE, active=False)} == {first: "withdrawn",
                                                                                       second: "active"}
    store.count_correction(db, second, supported=True)
    store.count_correction(db, second, supported=False)
    with pytest.raises(ValidationError):
        store.record_correction(db, relations.SHARED_SCOPE, "authoritative_view", "primary", T0)
    db.close()
    again = instance_store.connect(path)
    try:
        held = store.corrections(again, SCOPE)[0]
        assert (held["value"], held["support"], held["contradiction"]) == ("records.internal:8443", 1, 1)
        assert store.forget_scope(again, SCOPE)["corrections"] == 2
        assert store.corrections(again, SCOPE, active=False) == [] and store.corrections(again, ELSEWHERE)
        other = store.corrections(again, ELSEWHERE)[0]["id"]
        assert store.delete_correction(again, other) == 1 and store.corrections(again, ELSEWHERE) == []
    finally:
        again.close()


def test_a_restore_keeps_the_live_corrections_and_version_states(individual, tmp_path):
    db, path = individual
    kept = store.record_correction(db, SCOPE, "authoritative_view", "primary", T0)
    dropped = store.record_correction(db, ELSEWHERE, "authoritative_view", "mirror", T0)
    config.set_mode(db, "observe")
    key = config.scope_key(db, "files", "/srv/records")
    synthetic.write(db, synthetic.stream(4, 8, [synthetic.Situation(ACK, "fresh_read")], scope=SCOPE))
    version = learn.consolidate(db, T0 + 1000, budget=50)["version"]
    store.to_shadow(db, version, T0 + 1001)
    store.adopt(db, version, T0 + 1002)
    archive = checkpoints.create(db, path, checkpoints.default_dir(path), T0 + 1003)
    store.delete_correction(db, dropped)
    store.count_correction(db, kept, supported=True)
    store.rollback(db, T0 + 1004)
    config.set_mode(db, "active")
    copy_path = tmp_path / "copy.sqlite"
    out = checkpoints.restore(db, archive["id"], copy_path, T0 + 1005)
    assert out["foresight_carried"] == {"foresight_corrections": 1, "foresight_versions": 1}
    copy = instance_store.connect(copy_path)
    try:
        assert [c["id"] for c in store.corrections(copy, SCOPE)] == [kept] and store.corrections(copy, ELSEWHERE) == []
        assert store.corrections(copy, SCOPE)[0]["support"] == 1
        assert store.version(copy, version)["state"] == "rolled_back" and store.current(copy) is None
        assert config.mode(copy) == "active"                                 # the owner's current setting
        assert config.scope_key(copy, "files", "/srv/records") == key        # the archive's salt, kept
    finally:
        copy.close()


# ---- the shared scope ------------------------------------------------------------------------------------------------

def test_shared_rows_carry_only_words_and_counts(individual):
    db, _ = individual
    situations = [synthetic.Situation(ACK, "fresh_read", p_unresolved=0.3, effects={"target_changed": 0.6},
                                      context={"channel": "same_channel", "env_class": "0123456789abcdef"}),
                  synthetic.Situation(cues("common_origin"), "seek_separating_observation", p_unresolved=0.5,
                                      allowed=("seek_separating_observation", "finish"))]
    synthetic.write(db, synthetic.stream(5, 30, situations, scope=SCOPE))
    version = learn.consolidate(db, T0 + 5000, budget=100)["version"]
    shared = store.assoc_rows(db, version, scope=relations.SHARED_SCOPE)
    assert shared and {a["kind"] for a in shared} <= set(learn.SHARED_KINDS)
    assert relations.SHARED_ORDER_KEY in {a["key"] for a in shared}
    for a in shared:                                                         # a scan of the stored values
        assert relations.words_only(a["key"]) and a["scope"] == "shared"
        for column in ("n", "s", "ss", "hi", "missing", "internal", "contradictions", "at", "last_at"):
            assert a[column] is None or isinstance(a[column], (int, float))
    local = store.assoc_rows(db, version, scope=SCOPE, kind="ego")
    assert local and not relations.words_only(local[0]["key"])                # a digest stays in its own scope
    for bad in ((relations.SHARED_SCOPE, "ego", "0123456789abcdef|same_channel"),
                (relations.SHARED_SCOPE, "skill_exception", "0123456789abcdef|stale"),
                (relations.SHARED_SCOPE, "world", "0123456789abcdef|retry")):
        with pytest.raises(sqlite3.IntegrityError):
            with instance_store.write(db):
                db.execute("INSERT INTO foresight_assoc(id, version, scope, kind, key, n, s, ss, hi, missing, "
                           "internal, contradictions, state) VALUES(?,?,?,?,?,1,1,1,1,0,0,0,'active')",
                           (store.new_id("assoc"), version, *bad))
    sql = db.execute("SELECT sql FROM sqlite_master WHERE name='foresight_assoc'").fetchone()[0]
    assert "scope != 'shared' OR (kind IN ('world','critic','cue','order')" in sql

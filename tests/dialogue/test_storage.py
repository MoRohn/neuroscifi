"""Conversation's rows (migration 39, dialogue/store.py) and every way they leave: the schema's checks and trigger, an
upgrade from 38 that keeps every row, each forget (one exchange, since a time, a conversation, everything, what was
learned, one dimension, a forgotten partner's name), a restore or rewrite of an older archive that brings nothing of
it back, expiry that keeps the learned numbers, two persons that never mix, and the settings row a restore carries
as it stands. No model is called."""
from contextlib import closing
import re
import sqlite3

import pytest

from neuroscifi.dialogue import config, learn, store, style
from neuroscifi.instance import checkpoints, evidence, governance, schema
from neuroscifi.instance import store as instance_store
from neuroscifi.instance.errors import NotFound
from neuroscifi.voice import transcripts

T0 = 1_800_000_000.0
DAY = 86400.0
FAMILY = "0123456789abcdef"          # a Pocket family's digest (webcortex.state.family_digest: 16 hex)
PARTNER = "Alice-zq9"


@pytest.fixture
def individual(tmp_path):
    path = tmp_path / "i.sqlite"
    db = instance_store.create(path, T0)
    try:
        yield db, path
    finally:
        db.close()


def turn(db, *, person=store.OWNER, thread=None, said="tell me how your day went today", at=T0, voice=None,
         situation="casual"):
    thread = thread or store.new_id("dh_")
    with instance_store.write(db):
        tid = store.add_turn(db, person=person, thread=thread, surface="console", said=said, reply="Quiet, mostly.",
                             situation=situation, detail={}, now=at, voice_session=voice)
    return tid, thread


def seen(db, tid, thread, *, person=store.OWNER, dimension="length", direction=1, source="feedback", at=T0,
         said=None):
    with instance_store.write(db):
        return store.add_evidence(db, person=person, dimension=dimension, direction=direction, scope="thread",
                                  situation="casual", source=source, weight=learn.WEIGHT[source], said=said,
                                  turn_id=tid, thread=thread, now=at)


def three_conversations(db, *, person=store.OWNER, at=T0, dimension="length", direction=1, source="feedback", n=3):
    """`n` conversations, each with one observation the same way: [(turn id, thread, evidence id)]."""
    out = []
    for i in range(n):
        tid, thread = turn(db, person=person, at=at + i * DAY)
        out.append((tid, thread, seen(db, tid, thread, person=person, dimension=dimension, direction=direction,
                                      source=source, at=at + i * DAY + 1)))
    return out


def count(db, table, where="1", params=()):
    return db.execute(f"SELECT count(*) FROM {table} WHERE {where}", params).fetchone()[0]


def ids(db, table):
    return {r[0] for r in db.execute(f"SELECT id FROM {table}")}


# ---- migration 39 --------------------------------------------------------------------------------------------------

def test_migration_39_holds_its_words_its_limits_and_its_voice_cascade(individual):
    db, _ = individual
    assert schema.MIGRATIONS.index(schema._MIGRATION_39) + 1 == schema.DIALOGUE_VERSION == 39 <= schema.SCHEMA_VERSION
    assert schema.DIALOGUE_DIMENSIONS == tuple(style.DIMENSIONS)
    assert set(schema.DIALOGUE_TABLES) <= {r[0] for r in db.execute("SELECT name FROM sqlite_master")}
    tid, thread = turn(db)
    bad = [
        ("INSERT INTO dialogue_turns(id,person,thread,surface,said,reply,situation,at) VALUES(?,?,?,?,?,?,?,?)",
         ("dt_x", "owner", thread, "console", "hi", "hello", "casual", T0)),                       # not an id
        ("INSERT INTO dialogue_turns(id,person,thread,surface,said,reply,situation,at) VALUES(?,?,?,?,?,?,?,?)",
         (store.new_id("dt_"), "p" * 65, thread, "console", "hi", "hello", "casual", T0)),           # person too long
        ("INSERT INTO dialogue_turns(id,person,thread,surface,said,reply,situation,at) VALUES(?,?,?,?,?,?,?,?)",
         (store.new_id("dt_"), "owner", thread, "console", "hi", "hello", "gossip", T0)),            # no such situation
        ("INSERT INTO dialogue_evidence(id,person,dimension,direction,scope,situation,source,weight,at) "
         "VALUES(?,?,?,?,?,?,?,?,?)", (store.new_id("de_"), "owner", "agreement", 1, "always", "any", "said", 3.0, T0)),
        ("INSERT INTO dialogue_evidence(id,person,dimension,direction,scope,situation,source,weight,at) "
         "VALUES(?,?,?,?,?,?,?,?,?)", (store.new_id("de_"), "owner", "note", 0, "always", "any", "said", 3.0, T0)),
        ("INSERT INTO dialogue_evidence(id,person,dimension,direction,scope,situation,source,weight,at) "
         "VALUES(?,?,?,?,?,?,?,?,?)", (store.new_id("de_"), "owner", "length", 1, "thread", "any", "said", 3.0, T0)),
        ("INSERT INTO dialogue_evidence(id,person,dimension,direction,scope,situation,source,weight,at) "
         "VALUES(?,?,?,?,?,?,?,?,?)", (store.new_id("de_"), "owner", "length", 1, "always", "any", "said", 5.0, T0)),
        ("INSERT INTO dialogue_habits(id,person,dimension,situation,direction,state,basis,reason,created_at,"
         "changed_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
         (store.new_id("db_"), "owner", "length", "any", 1, "adopted", "{}", "Some Words", T0, T0)),
    ]
    for sql, params in bad:
        with pytest.raises(sqlite3.IntegrityError):
            with instance_store.write(db):
                db.execute(sql, params)
    habit = ("INSERT INTO dialogue_habits(id,person,dimension,situation,direction,state,basis,created_at,changed_at) "
             "VALUES(?,?,?,?,?,?,?,?,?)")
    with instance_store.write(db):
        db.execute(habit, (store.new_id("db_"), "owner", "length", "any", 1, "adopted", "{}", T0, T0))
        db.execute(habit, (store.new_id("db_"), FAMILY, "length", "any", 1, "adopted", "{}", T0, T0))   # another person
    with pytest.raises(sqlite3.IntegrityError):              # one adopted habit per person, dimension and situation
        with instance_store.write(db):
            db.execute(habit, (store.new_id("db_"), "owner", "length", "any", -1, "adopted", "{}", T0, T0))
    # a voice session's exchanges, and what was learned from them, go with the session (dialogue_turns_voice_gone)
    sid = transcripts.start_session(db, "owner", "console:x1", "voice_text", T0)
    spoken, spoken_thread = turn(db, voice=sid)
    seen(db, spoken, spoken_thread)
    with instance_store.write(db):
        db.execute("DELETE FROM voice_sessions WHERE id=?", (sid,))
    assert ids(db, "dialogue_turns") == {tid} and count(db, "dialogue_evidence") == 0


def test_a_38_file_upgrades_with_every_row_and_one_safety_copy(tmp_path, monkeypatch):
    path = tmp_path / "at38.sqlite"
    with monkeypatch.context() as m:
        m.setattr(schema, "MIGRATIONS", schema.MIGRATIONS[:38])
        m.setattr(schema, "SCHEMA_VERSION", 38)
        m.setattr(instance_store, "SCHEMA_VERSION", 38)
        m.setattr(instance_store, "SAFETY_COPY_LAST", 38)
        db = instance_store.create(path, T0)
        with instance_store.write(db):
            db.execute("INSERT INTO pending(epoch,kind,scope,question,created_at) VALUES(NULL,'ask','mechanism',"
                       "'which way?',?)", (T0,))
        db.close()
    with closing(sqlite3.connect(path)) as raw:
        before = {t: raw.execute(f"SELECT * FROM {t} ORDER BY rowid").fetchall()
                  for (t,) in raw.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    taken, create = [], checkpoints.create

    def watched(db, *args, **kwargs):
        taken.append(db.execute("PRAGMA user_version").fetchone()[0])
        return create(db, *args, **kwargs)
    monkeypatch.setattr(checkpoints, "create", watched)
    db = instance_store.open_existing(path)
    try:
        assert db.execute("PRAGMA user_version").fetchone()[0] == schema.SCHEMA_VERSION == 42
        assert taken == [38] and config.get(db)["talk"] is True       # no row: the defaults
    finally:
        db.close()
    with closing(sqlite3.connect(path)) as raw:
        after = {t: raw.execute(f"SELECT * FROM {t} ORDER BY rowid").fetchall()
                 for (t,) in raw.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert set(after) - set(before) == set(schema.DIALOGUE_TABLES + schema.GROWTH_TABLES + schema.REST_TABLES
                                           + schema.NERVOUS_GROWTH_TABLES)                 # (42's, empty)
    assert all(after[t] == [] for t in schema.DIALOGUE_TABLES)
    same = set(before) - {"checkpoints", "counters", "sqlite_sequence", "meta", "deletion_log"}
    assert {t: after[t] for t in same} == {t: before[t] for t in same} and before["pending"]


# ---- forgetting ----------------------------------------------------------------------------------------------------

def test_forgetting_one_exchange_takes_its_evidence_and_voice_lines_and_nothing_else(individual, tmp_path):
    db, path = individual
    sid = transcripts.start_session(db, "owner", "console:x1", "voice_text", T0)
    asked = transcripts.upsert(db, sid, "u1", speaker="user", source="asr", status="final",
                               text="how was your day", now=T0)
    tid, thread = turn(db, voice=sid)
    transcripts.upsert(db, sid, "n1", speaker="neuroscifi", source="model", status="final", text="Quiet, mostly.",
                       now=T0 + 1, detail={"turn": tid, "responding_to": "u1"})
    transcripts.upsert(db, sid, "u2", speaker="user", source="asr", status="final", text="and tomorrow", now=T0 + 2)
    gone = seen(db, tid, thread)
    other, other_thread = turn(db, thread=thread, at=T0 + 60)
    kept = seen(db, other, other_thread, at=T0 + 61)
    checkpoints.create(db, path, tmp_path / "cps", T0 + 100)
    with pytest.raises(NotFound):
        store.forget_turns(db, store.OWNER, T0 + 200, turn_id=store.new_id("dt_"))
    out = store.forget_turns(db, store.OWNER, T0 + 200, turn_id=tid)
    assert out["turns"] == 1 and out["evidence"] == 1 and out["checkpoints_stale"]
    assert ids(db, "dialogue_turns") == {other} and ids(db, "dialogue_evidence") == {kept}
    assert ids(db, "dialogue_forgotten") == {tid, gone}
    lines = {r[0] for r in db.execute("SELECT utterance FROM voice_segments WHERE session_id=?", (sid,))}
    assert lines == {"u2"} and asked["id"] not in {r[0] for r in db.execute("SELECT id FROM voice_segments")}
    assert db.execute("SELECT target_kind, target_id FROM deletion_log ORDER BY id DESC LIMIT 1").fetchone() == \
        (store.DELETION_KIND, tid)
    assert store.DELETION_KIND in checkpoints.REWRITABLE_KINDS


def test_forgetting_since_a_time_a_conversation_and_everything(individual):
    db, _ = individual
    a = three_conversations(db)
    told = store.set_preference(db, store.OWNER, "warmth", 1, T0)         # a standing instruction, no turn
    family = turn(db, person=FAMILY)
    assert store.forget_turns(db, store.OWNER, T0 + 10 * DAY, since=T0 + 2 * DAY)["turns"] == 1
    assert ids(db, "dialogue_turns") == {a[0][0], a[1][0], family[0]}
    assert store.forget_turns(db, store.OWNER, T0 + 10 * DAY, thread=a[0][1])["turns"] == 1
    assert ids(db, "dialogue_turns") == {a[1][0], family[0]} and told in ids(db, "dialogue_evidence")
    out = store.forget_turns(db, store.OWNER, T0 + 10 * DAY)                # everything this person said
    assert out["turns"] == 1 and ids(db, "dialogue_turns") == {family[0]}
    assert store.evidence(db, store.OWNER, active=False) == [] and told in ids(db, "dialogue_forgotten")


LEARNED = ("trial", "adopted")     # Day 1 package 8: a new habit is tried first (instance/learning_gate.py)


def test_forgetting_what_was_learned_all_or_one_dimension_keeps_what_was_said(individual):
    db, _ = individual
    a = three_conversations(db)
    warm = seen(db, a[0][0], a[0][1], dimension="warmth", at=T0 + 5)
    learn.consolidate(db, T0 + 4 * DAY)
    assert [h["dimension"] for h in store.habits(db, store.OWNER, states=LEARNED)] == ["length"]
    out = store.forget_learned(db, store.OWNER, T0 + 5 * DAY, dimension="warmth")
    assert out["evidence"] == 1 and warm in ids(db, "dialogue_forgotten") and out["habits"] == 0
    assert len(store.evidence(db, store.OWNER)) == 3 and count(db, "dialogue_turns") == 3
    out = store.forget_learned(db, store.OWNER, T0 + 5 * DAY)
    assert out["evidence"] == 3 and out["habits"] == 1 and count(db, "dialogue_turns") == 3
    assert store.habits(db, store.OWNER, states=LEARNED) == [] and \
        [h["reason"] for h in store.habits(db, store.OWNER, states=("retired",))] == ["support_forgotten"]


def _teach(db, partner=PARTNER):
    evidence.start_epoch(db, "bench", T0)
    for i in range(3):
        evidence.observe(db, {"id": f"bench-w{i}", "epoch": "bench", "channel": "word", "action": 0, "bit": i % 2,
                              "root": partner}, T0 + i)


def _naming(db):
    """(table, column) of every conversation value that names the partner as a word, in any case."""
    rx = re.compile(rf"(?<!\w){re.escape(PARTNER)}(?!\w)", re.IGNORECASE)
    out = set()
    for t in schema.DIALOGUE_TABLES:
        cur = db.execute(f"SELECT * FROM {t}")
        names = [d[0] for d in cur.description]
        out |= {(t, c) for row in cur for c, v in zip(names, row) if isinstance(v, str) and rx.search(v)}
    return out


def test_forgetting_a_partner_takes_every_exchange_naming_them_live_and_restored(individual, tmp_path):
    db, path = individual
    _teach(db)
    named, thread = turn(db, said=f"I had lunch with {PARTNER.lower()} today, it was nice")       # any case
    seen(db, named, thread)
    other, other_thread = turn(db, said="I had lunch alone today and it was fine", at=T0 + 60)
    note = seen(db, other, other_thread, dimension="note", direction=0, source="said", at=T0 + 61,
                said=f"talk to me the way {PARTNER} does")
    longer, _ = turn(db, said=f"{PARTNER}x is a different word altogether here", at=T0 + 120)    # word boundary
    sid = transcripts.start_session(db, "owner", "console:x1", "voice_text", T0)
    spoken, _ = turn(db, said="the café was busy, as usual today", voice=sid, at=T0 + 180)
    transcripts.upsert(db, sid, "n1", speaker="neuroscifi", source="model", status="final",
                       text=f"Was {PARTNER} there?",
                       now=T0 + 181, detail={"turn": spoken})
    with instance_store.write(db):
        db.execute("UPDATE dialogue_turns SET reply=? WHERE id=?", (f"Did {PARTNER} come too?", spoken))
    archive = checkpoints.create(db, path, tmp_path / "cps", T0 + 200)
    assert _naming(db)

    assert governance.forget_partner(db, PARTNER, T0 + 300)["status"] == "forgotten"
    assert _naming(db) == set() and ids(db, "dialogue_turns") == {other, longer}
    assert note not in ids(db, "dialogue_evidence") and {named, spoken, note} <= ids(db, "dialogue_forgotten")
    checkpoints.restore(db, archive["id"], tmp_path / "copy.sqlite", T0 + 400)
    with closing(sqlite3.connect(tmp_path / "copy.sqlite")) as copy:
        assert _naming(copy) == set() and ids(copy, "dialogue_turns") == {other, longer}


# ---- restore and rewrite -------------------------------------------------------------------------------------------

def test_a_restore_of_an_older_archive_brings_back_nothing_forgotten_withdrawn_or_retired(individual, tmp_path):
    db, path = individual
    a = three_conversations(db)
    three_conversations(db, person=FAMILY, dimension="warmth")
    learn.consolidate(db, T0 + 4 * DAY)
    (habit,) = store.habits(db, store.OWNER, states=LEARNED)
    (family_habit,) = store.habits(db, FAMILY, states=LEARNED)
    told = store.set_preference(db, store.OWNER, "humour", -1, T0 + 4 * DAY)
    archive = checkpoints.create(db, path, tmp_path / "cps", T0 + 5 * DAY)
    store.forget_turns(db, store.OWNER, T0 + 6 * DAY, turn_id=a[0][0])               # one exchange
    store.withdraw(db, store.OWNER, told, T0 + 6 * DAY)                               # one learned item off
    store.retire_habit(db, FAMILY, family_habit["id"], T0 + 6 * DAY)                  # the person rejects a habit
    live_habits = {r[0]: r[1:] for r in db.execute("SELECT id, state, reason FROM dialogue_habits")}
    assert live_habits[habit["id"]][0] == "trial"           # two conversations still carry it

    checkpoints.restore(db, archive["id"], tmp_path / "copy.sqlite", T0 + 7 * DAY)
    with closing(sqlite3.connect(tmp_path / "copy.sqlite")) as copy:
        assert ids(copy, "dialogue_turns") == ids(db, "dialogue_turns")
        assert a[0][0] not in ids(copy, "dialogue_turns") and a[0][2] not in ids(copy, "dialogue_evidence")
        assert copy.execute("SELECT state FROM dialogue_evidence WHERE id=?", (told,)).fetchone() == ("withdrawn",)
        assert {r[0]: r[1:] for r in copy.execute("SELECT id, state, reason FROM dialogue_habits")} == live_habits
        assert ids(copy, "dialogue_forgotten") == ids(db, "dialogue_forgotten")
    # the archive was made stale by a conversation forget only: rewritten in place, valid, without the exchange
    done = checkpoints.rewrite_stale(db, T0 + 8 * DAY)
    assert [r["id"] for r in done["rewritten"]] == [archive["id"]] and done["not_rewritten"] == []
    assert checkpoints.listing(db)[0]["status"] == "valid"
    checkpoints.restore(db, archive["id"], tmp_path / "again.sqlite", T0 + 9 * DAY)
    with closing(sqlite3.connect(tmp_path / "again.sqlite")) as copy:
        assert a[0][0] not in ids(copy, "dialogue_turns") and a[0][2] not in ids(copy, "dialogue_evidence")


def test_a_restore_brings_back_nothing_that_had_expired(individual, tmp_path):
    db, path = individual
    old, recent = turn(db, at=T0)[0], turn(db, at=T0 + 100 * DAY)[0]
    archive = checkpoints.create(db, path, tmp_path / "cps", T0 + 101 * DAY)
    now = T0 + 200 * DAY
    assert store.expire(db, now, config.get(db)["keep_days"]) == 1
    checkpoints.restore(db, archive["id"], tmp_path / "copy.sqlite", now)
    with closing(sqlite3.connect(tmp_path / "copy.sqlite")) as copy:
        assert ids(copy, "dialogue_turns") == ids(db, "dialogue_turns") == {recent} and old != recent


def test_the_conversation_settings_are_carried_as_they_stand_so_a_restore_never_switches_talking_back_on(
        individual, tmp_path):
    db, path = individual
    archive = checkpoints.create(db, path, tmp_path / "cps", T0)          # no row: talking and learning on
    config.set_(db, {"talk": False, "learn": False, "keep_days": 30})
    assert "dialogue" in checkpoints.CARRIED_ROWS
    checkpoints.restore(db, archive["id"], tmp_path / "copy.sqlite", T0 + 10)
    copy = instance_store.connect(tmp_path / "copy.sqlite")
    try:
        assert config.get(copy) == config.get(db) and config.get(copy)["talk"] is False
    finally:
        copy.close()
    with instance_store.write(db):                                         # a damaged row reads as everything off
        db.execute("UPDATE meta SET value='{not json' WHERE key=?", (config.KEY,))
    assert config.get(db)["talk"] is False and config.get(db)["learn"] is False
    checkpoints.restore(db, archive["id"], tmp_path / "damaged.sqlite", T0 + 20)
    copy = instance_store.connect(tmp_path / "damaged.sqlite")
    try:
        assert config.get(copy)["talk"] is False and config.get(copy)["learn"] is False
    finally:
        copy.close()


def test_a_restore_never_brings_back_the_switches_of_a_family_removed_since(individual, tmp_path):
    """The row holds each family's own switches under its digest; the live row wins whole, so a family removed
    after the archive was written (config.forget_person) has none in the copy, and the others keep theirs."""
    db, path = individual
    other = "fedcba9876543210"
    config.set_(db, {"learn": False}, person=FAMILY)
    config.set_(db, {"talk": False}, person=other)
    archive = checkpoints.create(db, path, tmp_path / "cps", T0)
    with instance_store.write(db):
        config.forget_person(db, FAMILY)
    assert FAMILY not in config._held(db)[config.PEOPLE]
    checkpoints.restore(db, archive["id"], tmp_path / "copy.sqlite", T0 + 10)
    with closing(sqlite3.connect(tmp_path / "copy.sqlite")) as copy:
        row = copy.execute("SELECT value FROM meta WHERE key=?", (config.KEY,)).fetchone()
        assert row == db.execute("SELECT value FROM meta WHERE key=?", (config.KEY,)).fetchone()
        assert FAMILY not in row[0] and config.get(copy, other)["talk"] is False
        assert config.get(copy, FAMILY) == config.get(copy) | {"talk": True, "learn": True}


def test_a_habit_the_person_rejected_stays_rejected_in_a_restored_copy(individual, tmp_path):
    """store.retire_habit records 'withdrawn'; held()/carry() keep that reason, and learn refuses a withdrawn habit,
    so a later pass on the restored copy, where a fourth conversation agrees too, does not adopt it again."""
    db, path = individual
    three_conversations(db, person=FAMILY)
    learn.consolidate(db, T0 + 4 * DAY)
    (habit,) = store.habits(db, FAMILY, states=LEARNED)
    archive = checkpoints.create(db, path, tmp_path / "cps", T0 + 5 * DAY)       # the habit (on trial) in the archive
    store.retire_habit(db, FAMILY, habit["id"], T0 + 6 * DAY)
    checkpoints.restore(db, archive["id"], tmp_path / "copy.sqlite", T0 + 7 * DAY)
    copy = instance_store.connect(tmp_path / "copy.sqlite")
    try:
        retired = [(h["id"], h["state"], h["reason"])
                   for h in store.habits(copy, FAMILY, states=("trial", "adopted", "retired"))]
        assert retired == [(habit["id"], "retired", "withdrawn")]
        tid, thread = turn(copy, person=FAMILY, at=T0 + 8 * DAY)                       # more support, not a new try
        seen(copy, tid, thread, person=FAMILY, at=T0 + 8 * DAY + 1)
        assert learn.consolidate(copy, T0 + 9 * DAY)["adopted"] == 0 and store.habits(copy, FAMILY, states=LEARNED) == []
    finally:
        copy.close()


# ---- expiry and persons --------------------------------------------------------------------------------------------

def test_expiry_removes_what_was_said_and_keeps_the_learned_numbers(individual):
    """Six conversations in a casual manner (weak evidence, 0.2 each) make a habit; their text expires, the numbers
    stay, and so does the habit, also when another person forgets something later."""
    db, _ = individual
    old = three_conversations(db, at=T0 - 300 * DAY, dimension="formality", direction=-1, source="manner", n=6)
    learn.consolidate(db, T0 - 290 * DAY)
    (habit,) = store.habits(db, store.OWNER, states=("trial",))
    with instance_store.write(db):      # Day 1 package 8: as a trial its baseline settled (learn.settle_trial)
        db.execute("UPDATE dialogue_habits SET state='adopted' WHERE id=?", (habit["id"],))
    recent, _ = turn(db, at=T0 - DAY)
    assert learn.due(db, T0) is True                             # nothing new was observed: the old text is due
    out = learn.consolidate(db, T0)
    assert out["expired"] == 6 and ids(db, "dialogue_turns") == {recent}
    rows = store.evidence(db, store.OWNER)
    assert {r["id"] for r in rows} == {e for _, _, e in old} and all(r["turn_id"] is None for r in rows)
    assert [h["id"] for h in store.habits(db, store.OWNER)] == [habit["id"]]
    assert learn.due(db, T0 + 60) is False
    # what another person forgets later never touches it (support is counted from this person's own evidence)
    other, _ = turn(db, person=FAMILY, at=T0)
    store.forget_turns(db, FAMILY, T0 + 60, turn_id=other)
    assert [h["id"] for h in store.habits(db, store.OWNER)] == [habit["id"]]


def test_two_persons_never_mix(individual):
    db, _ = individual
    owner = [turn(db, at=T0 + i * DAY) for i in range(2)]
    for i, (tid, thread) in enumerate(owner):
        seen(db, tid, thread, at=T0 + i * DAY + 1)
    tid, thread = turn(db, person=FAMILY, at=T0 + 2 * DAY)
    seen(db, tid, thread, person=FAMILY, at=T0 + 2 * DAY + 1)
    # three conversations reacted the same way, but two were the owner's and one the family's: nobody has a habit
    learn.consolidate(db, T0 + 4 * DAY)
    assert store.habits(db, store.OWNER) == [] and store.habits(db, FAMILY) == []
    assert {r["person"] for r in store.evidence(db, FAMILY)} == {FAMILY} and len(store.evidence(db, FAMILY)) == 1
    assert [t["id"] for t in store.turns(db, FAMILY)] == [tid]
    assert store.thread_for(db, FAMILY, T0 + 2 * DAY + 60) == thread
    assert store.thread_for(db, store.OWNER, T0 + 2 * DAY + 60) != thread
    with pytest.raises(NotFound):
        store.forget_turns(db, store.OWNER, T0 + 5 * DAY, turn_id=tid)
    store.forget_turns(db, FAMILY, T0 + 5 * DAY)
    assert count(db, "dialogue_turns", "person=?", (store.OWNER,)) == 2 and len(store.evidence(db, store.OWNER)) == 2


def test_pockets_count_of_conversation_replies_leaves_after_an_hour(tmp_path):
    """Pocket's own file keeps only when a family was answered in conversation, for the hourly limit (forget rule
    `talks`): gone after an hour, and at once when the family has no device left."""
    from neuroscifi.pocket.server import Store
    pocket = Store(tmp_path / "pocket.sqlite")
    pocket.pair()
    with closing(sqlite3.connect(tmp_path / "pocket.sqlite")) as raw, raw:
        (family,) = raw.execute("SELECT family FROM members").fetchone()
        raw.executemany("INSERT INTO talks VALUES(?,?)", [(family, T0), (family, T0 + 3000), ("gone", T0 + 3000)])
        Store.expire(raw, T0 + 3700)
        assert raw.execute("SELECT family, at FROM talks").fetchall() == [(family, T0 + 3000)]

"""The one forget (instance/forgetting.py, DAY1 package 1 item 3, UAT-04): what was named, every later exchange that
repeats it with what was learned from it (MIND-02), every archive that holds it at once (SEC-03, WEB-20, OPS-01), a
forget killed before its archives were rewritten finished later (OPS-10), a project's name (WEB-21), the words that say
what remains, and a store that joins with register(). No model is called; invented words only."""
from contextlib import closing
import io
import sqlite3

import pytest

from neuroscifi import archive
from neuroscifi.dialogue import cli as talk, store as dstore
from neuroscifi.instance import checkpoints, forgetting, store
from neuroscifi.instance.errors import NotFound

T0 = 1_800_000_000.0
DAY = 86400.0
FAMILY = "0123456789abcdef"
CAR = "I drive a 2015 Zorvex Quillo, it is small but it never lets me down"


@pytest.fixture
def individual(tmp_path):
    path = tmp_path / "i.sqlite"
    db = store.create(path, T0)
    try:
        yield db, path
    finally:
        db.close()


def say(db, said, reply, at, *, person=dstore.OWNER, look_up=None, learned=False):
    with store.write(db):
        thread = dstore.thread_for(db, person, at)
        tid = dstore.add_turn(db, person=person, thread=thread, surface="console", said=said, reply=reply,
                              situation="casual", detail={}, now=at, look_up=look_up)
        if learned:
            dstore.add_evidence(db, person=person, dimension="note", direction=0, scope="always", situation="any",
                                source="said", weight=4.0, said=said[:300], turn_id=tid, thread=thread, now=at)
    return tid


def ids(db, table="dialogue_turns"):
    return {r[0] for r in db.execute(f"SELECT id FROM {table}")}


def decoded(path) -> bytes:
    out = io.BytesIO()
    with open(path, "rb") as source:
        archive.unpack(source, out)
    return out.getvalue()


def hits(db, word) -> int:
    """Archives in the registry (not deleted) whose decoded bytes hold `word`."""
    return sum(word.encode() in decoded(r["path"]) for r in checkpoints.listing(db)
               if r["status"] not in ("deleted", "missing"))


def days_of_talk(db):
    """The car told on day 1; Neuro repeats it on days 2 and 4 (MIND-02); other talk in between and after."""
    told = say(db, CAR, "Nice, small cars are easy to park.", T0, learned=True)
    other = say(db, "the weather was grey all day", "Grey days are long.", T0 + DAY)
    again = say(db, "what car do I drive?", "A 2015 Zorvex Quillo. You said it's small.", T0 + DAY + 60, learned=True)
    named = say(db, "remind me what I said about my car", "That your Quillo never lets you down.", T0 + 3 * DAY)
    later = say(db, "I baked bread today", "Fresh bread is the best smell.", T0 + 4 * DAY)
    return told, other, again, named, later


# ---- MIND-02: the later exchanges that repeat it go with it --------------------------------------------------------

def test_forgetting_the_telling_exchange_takes_every_later_exchange_that_repeats_it(individual):
    db, _ = individual
    told, other, again, named, later = days_of_talk(db)
    out = forgetting.forget(db, "exchange", told, T0 + 5 * DAY)
    assert out["status"] == "forgotten" and out["removed"] == {"later exchanges": 3}      # 2 exchanges, 1 note
    assert ids(db) == {other, later}
    assert not db.execute("SELECT 1 FROM dialogue_turns WHERE said LIKE '%Quillo%' OR reply LIKE '%Quillo%' OR "
                          "said LIKE '%2015%' OR reply LIKE '%2015%'").fetchone()
    assert ids(db, "dialogue_evidence") == set() and {told, again, named} <= ids(db, "dialogue_forgotten")
    assert out["said"].startswith("Forgotten: that exchange, and 2 later exchanges that repeated it: “what car do I "
                                  "drive?”; “remind me what I said about my car”.")


def test_a_forget_of_one_person_never_reaches_another(individual):
    db, _ = individual
    told = say(db, CAR, "Nice.", T0)
    theirs = say(db, "my neighbour has a Zorvex Quillo too", "Same car!", T0 + 60, person=FAMILY)
    forgetting.forget(db, "exchange", told, T0 + DAY)
    assert ids(db) == {theirs}
    with pytest.raises(NotFound):
        forgetting.forget(db, "exchange", theirs, T0 + DAY)          # not the owner's exchange


def test_words_said_before_the_forgotten_exchange_are_not_its_own(individual):
    db, _ = individual
    say(db, "I visited Brellow last spring", "Brellow is lovely.", T0)
    told = say(db, "my sister Ammaline moved to Brellow", "Good for her.", T0 + DAY)
    town = say(db, "Brellow had a market today", "Nice.", T0 + 2 * DAY)              # only the town: kept
    sister = say(db, "Ammaline called me", "How is she?", T0 + 3 * DAY)               # the sister: a repeat
    forgetting.forget(db, "exchange", told, T0 + 4 * DAY)
    assert town in ids(db) and sister not in ids(db)


def test_how_we_talk_forget_uses_the_one_forget_and_says_what_was_done(individual):
    db, _ = individual
    told, other, *_ = days_of_talk(db)
    view = talk.change(db, dstore.OWNER, {"forget": told}, T0 + 5 * DAY)
    assert view["forgotten"]["said"].startswith("Forgotten: that exchange") and other in ids(db)
    view = talk.change(db, dstore.OWNER, {"forget": True}, T0 + 5 * DAY)
    assert ids(db) == set() and view["forgotten"]["said"].startswith("Forgotten: your conversations")


# ---- SEC-03, WEB-20, OPS-01: every archive, at once ---------------------------------------------------------------

def test_a_conversation_forget_rewrites_every_archive_at_once(individual, tmp_path):
    db, path = individual
    told, *_ = days_of_talk(db)
    checkpoints.create(db, path, tmp_path / "cps", T0 + 5 * DAY)
    checkpoints.create(db, path, tmp_path / "cps", T0 + 5 * DAY + 1)
    assert hits(db, "Quillo") == 2
    out = forgetting.forget(db, "exchange", told, T0 + 6 * DAY)
    assert len(out["checkpoints_rewritten"]) == 2 and out["checkpoints_stale"] == []
    assert hits(db, "Quillo") == 0 and {r["status"] for r in checkpoints.listing(db)} == {"valid"}
    assert "2 checkpoints rewritten without it." in out["said"]


def test_after_a_damaged_live_file_every_archive_unpacks_without_what_was_forgotten(individual, tmp_path):
    """OPS-01: `nsf archive unpack` replays nothing, so the archives themselves must no longer hold it."""
    db, path = individual
    told, *_ = days_of_talk(db)
    folder = tmp_path / "cps"
    checkpoints.create(db, path, folder, T0 + 5 * DAY)
    forgetting.forget(db, "exchange", told, T0 + 6 * DAY)
    for file in folder.glob("*.nsfa"):
        dest = tmp_path / f"unpacked-{file.stem}.sqlite"
        with open(file, "rb") as source, open(dest, "wb") as out:
            archive.unpack(source, out)
        with closing(sqlite3.connect(dest)) as copy:
            rows = copy.execute("SELECT said || reply FROM dialogue_turns").fetchall()
        assert rows and not any("Quillo" in r[0] or "2015" in r[0] for r in rows)


def test_a_forget_a_rewrite_cannot_redo_replaces_the_archives_with_a_new_one(individual, tmp_path):
    """A project's name is not replayed into a copy: the archives that hold it are deleted and one new checkpoint is
    made in their place (WEB-21: a restore no longer makes it the active project)."""
    db, path = individual
    from neuroscifi.webcortex import projects
    with store.write(db):
        projects.remember(db, "console", T0, project=projects.name("Velmora Garden"))
    old = checkpoints.create(db, path, tmp_path / "cps", T0 + 1)
    assert hits(db, "velmora garden") == 1
    out = forgetting.forget(db, "project", "Velmora Garden", T0 + 2)
    assert out["status"] == "forgotten" and projects.surface(db, "console")["project"] is None
    assert out["checkpoints_replaced"] == [old["id"]] and out["checkpoints_stale"] == []
    assert hits(db, "velmora garden") == 0 and "replaced by a new one" in out["said"]
    assert "velmora" not in str(db.execute("SELECT * FROM deletion_log").fetchall()).lower()
    restored = tmp_path / "r.sqlite"
    checkpoints.restore(db, out["checkpoint_created"], restored, T0 + 3)
    with closing(sqlite3.connect(restored)) as copy:
        assert copy.execute("SELECT project FROM web_surfaces").fetchall() in ([], [(None,)])


# ---- OPS-10: a forget killed before its archives were rewritten ----------------------------------------------------

def test_a_forget_killed_before_its_archives_is_finished_by_the_next_forget_or_start(individual, tmp_path,
                                                                                    monkeypatch):
    db, path = individual
    told, *_ = days_of_talk(db)
    checkpoints.create(db, path, tmp_path / "cps", T0 + 5 * DAY)

    def killed(db, now):
        raise KeyboardInterrupt
    monkeypatch.setattr(forgetting, "settle", killed)
    with pytest.raises(KeyboardInterrupt):
        forgetting.forget(db, "exchange", told, T0 + 6 * DAY)
    monkeypatch.undo()
    assert told not in ids(db) and hits(db, "Quillo") == 1          # the rows went; the archive still holds them
    with pytest.raises(NotFound):
        forgetting.forget(db, "exchange", told, T0 + 6 * DAY)       # nothing left to name
    assert forgetting.forget(db, "conversations", FAMILY, T0 + 6 * DAY, person=FAMILY)["status"] == "absent"
    assert hits(db, "Quillo") == 0 and checkpoints.listing(db)[0]["status"] == "valid"


def test_the_console_start_finishes_an_interrupted_forget(individual, tmp_path, monkeypatch):
    db, path = individual
    told, *_ = days_of_talk(db)
    checkpoints.create(db, path, tmp_path / "cps", T0 + 5 * DAY)
    monkeypatch.setattr(forgetting, "settle", lambda db, now: {})
    forgetting.forget(db, "exchange", told, T0 + 6 * DAY)
    monkeypatch.undo()
    assert hits(db, "Quillo") == 1
    from neuroscifi.console import server as console_server
    srv = console_server.ConsoleServer(path, 0, token="t" * 40, clock=lambda: T0 + 7 * DAY)
    try:
        assert hits(db, "Quillo") == 0
    finally:
        srv.server_close()


def test_a_repeated_research_forget_that_finds_nothing_still_rewrites_the_archives(individual, tmp_path, capsys):
    """OPS-10: `nsf forget research ID` again said "absent" and left the archives stale."""
    db, path = individual
    from neuroscifi.cli import main
    told, *_ = days_of_talk(db)
    checkpoints.create(db, path, tmp_path / "cps", T0 + 5 * DAY)
    with store.write(db):          # what a killed forget leaves: its rows gone, the archive stale
        dstore._drop(db, [told], (), T0 + 6 * DAY)
        db.execute("UPDATE checkpoints SET status='stale'")
        db.execute("INSERT INTO deletion_log(target_kind,target_id,requested_at,effects) VALUES(?,?,?,?)",
                   (dstore.DELETION_KIND, told, T0 + 6 * DAY, '{"checkpoints_stale": [1]}'))
    assert main(["forget", "research", "wt_" + "0" * 32, "--db", str(path)]) == 0
    capsys.readouterr()
    assert hits(db, "drive a 2015") == 0


# ---- a store joins -------------------------------------------------------------------------------------------------

def test_a_registered_store_is_reached_by_every_forget_live_and_in_a_restored_copy(individual, tmp_path, monkeypatch):
    db, path = individual
    with store.write(db):
        db.execute("CREATE TABLE toy_facts(id TEXT PRIMARY KEY, person TEXT, source TEXT, value TEXT)")
    told = say(db, CAR, "Nice.", T0)
    kept = say(db, "I like tea", "Me too.", T0 + 60)
    with store.write(db):
        db.executemany("INSERT INTO toy_facts VALUES(?,?,?,?)", [("tf_car", dstore.OWNER, told, "drives a Quillo"),
                                                                ("tf_tea", dstore.OWNER, kept, "likes tea")])
    seen = []

    def find(db, subject):
        seen.append(subject)
        marks = ",".join("?" * len(subject.turns)) or "NULL"
        return [r[0] for r in db.execute(f"SELECT id FROM toy_facts WHERE person=? AND source IN ({marks})",
                                         (subject.person, *subject.turns))]

    def remove(db, found, now):
        return sum(db.execute("DELETE FROM toy_facts WHERE id=?", (i,)).rowcount for i in found)

    def replay(copy, gone):
        return sum(copy.execute("DELETE FROM toy_facts WHERE id=?", (i,)).rowcount for i in gone)
    archived = checkpoints.create(db, path, tmp_path / "cps", T0 + 100)
    monkeypatch.setitem(forgetting._HOLDERS, "toy facts", forgetting.Holder(
        "toy facts", find=find, remove=remove, replay=replay,
        remains=lambda db, subject: "The toy keeps its count."))
    out = forgetting.forget(db, "exchange", told, T0 + 200)
    assert out["removed"] == {"toy facts": 1} and "The toy keeps its count." in out["remains"]
    assert seen[0].kind == "exchange" and seen[0].turns == (told,) and CAR in seen[0].words
    assert ids(db, "toy_facts") == {"tf_tea"} and "tf_car" in ids(db, "dialogue_forgotten")
    restored = tmp_path / "r.sqlite"
    checkpoints.restore(db, archived["id"], restored, T0 + 300, apply_tombstones=False)
    with closing(sqlite3.connect(restored)) as copy:          # rewritten in place: the archive itself lost it
        assert ids(copy, "toy_facts") == {"tf_tea"}


def test_a_knowledge_forget_from_the_console_rewrites_the_archives_and_says_what_remains(individual, tmp_path):
    """WEB-20: the console's Knowledge Forget left the statement in the archives (stale, never rewritten)."""
    db, path = individual
    from neuroscifi.webcortex import knowledge
    item = knowledge.assert_fact(db, "The Brellow ferry leaves at nine", T0)
    checkpoints.create(db, path, tmp_path / "cps", T0 + 1)
    assert hits(db, "Brellow ferry") == 1
    out = forgetting.forget(db, "knowledge", item["id"], T0 + 2)
    assert out["status"] == "forgotten" and len(out["checkpoints_rewritten"]) == 1 and hits(db, "Brellow ferry") == 0
    assert out["said"].startswith("Forgotten: that item of knowledge.")


def test_nine_later_asks_on_three_surfaces_find_nothing_of_a_forgotten_exchange(individual, tmp_path, monkeypatch):
    """Done-when of package 1 item 3: the person tells, repeats it on another surface, forgets it, then asks about it
    nine times over a week on the console, by voice and at the command line: the model is never given it, the live
    file and every archive hold none of it, and neither does any restore of an archive."""
    import sys
    from pathlib import Path
    from neuroscifi.dialogue import turn
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "dialogue"))
    from test_core import TALK, Model
    db, path = individual
    folder = tmp_path / "cps"
    m = Model("Noted.", read=TALK)
    told = turn.answer(db, CAR, T0, gateway=m, surface="console")["turn"]
    turn.answer(db, "the Zorvex Quillo needs new tyres this week", T0 + DAY, gateway=m, surface="voice")
    checkpoints.create(db, path, folder, T0 + 2 * DAY)
    out = talk.change(db, dstore.OWNER, {"forget": told}, T0 + 3 * DAY)
    assert out["forgotten"]["said"]
    m.seen.clear()
    asks = ["what car do I drive?", "remind me what I said about my car", "do you remember my Quillo?"]
    for i, (surface, text) in enumerate((s, t) for s in ("console", "voice", "cli") for t in asks):
        reply = turn.answer(db, text, T0 + (4 + i * 0.5) * DAY, gateway=m, surface=surface)
        assert reply is None or reply["kind"] == "talk"
    given = repr(m.seen)
    assert "Zorvex" not in given and "2015" not in given and "tyres" not in given
    for live in (path, path.with_name(path.name + "-wal")):          # the live file and its write-ahead log
        assert not live.exists() or b"Zorvex" not in live.read_bytes(), live.name
    assert hits(db, "Zorvex") == 0
    checkpoints.create(db, path, folder, T0 + 9 * DAY)
    for row in checkpoints.listing(db):
        if row["status"] in ("deleted", "missing"):
            continue
        for tombstones in (True, False):
            dest = tmp_path / f"r-{row['id']}-{tombstones}.sqlite"
            checkpoints.restore(db, row["id"], dest, T0 + 10 * DAY, apply_tombstones=tombstones)
            assert b"Zorvex" not in dest.read_bytes(), (row["id"], tombstones)


def test_what_carries_the_forgotten_content_goes_and_what_shares_a_common_or_public_word_stays(individual):
    """Day 1 review of package 1, findings 4 and 5: Neuro's lower-case repetition goes with what it repeats and never
    reaches a later prompt; what only shares a common or public word stays; the person is told what went besides."""
    db, _ = individual
    told = say(db, "i'm allergic to penicillin", "Got it, thanks for telling me.", T0)
    advice = say(db, "Which antibiotics should I avoid?", "Since you react to penicillin, avoid amoxicillin as well.",
                 T0 + 60)
    hives = say(db, "Penicillin gives me hives, by the way.", "Hives are miserable.", T0 + 120)
    trip = say(db, "I'm off to Leeds on Friday to see my sister.", "Have a good trip.", T0 + DAY)
    holiday = say(db, "Is Friday a bank holiday?", "Not this week.", T0 + 2 * DAY)
    market = say(db, "I love Leeds market", "It's a great market.", T0 + 2 * DAY + 60)
    visit = say(db, "My sister in Leeds says hello", "Say hello back.", T0 + 2 * DAY + 120)
    out = forgetting.forget(db, "exchange", told, T0 + 3 * DAY)
    assert advice not in ids(db) and hives not in ids(db)
    assert not db.execute("SELECT 1 FROM dialogue_turns WHERE lower(said || reply) LIKE '%penicillin%'").fetchone()
    assert out["also"] == ["Which antibiotics should I avoid?", "Penicillin gives me hives, by the way."]
    assert "“Which antibiotics should I avoid?”; “Penicillin gives me hives, by the way.”" in out["said"]
    out = forgetting.forget(db, "exchange", trip, T0 + 4 * DAY)
    assert {holiday, market} <= ids(db) and visit not in ids(db) and out["also"] == ["My sister in Leeds says hello"]


def test_only_an_archive_a_forget_made_stale_is_replaced_and_never_the_restore_history(individual, tmp_path):
    """Day 1 review of package 1, finding 6: archives made stale by a routine expiry are left as they are (the
    person's restore history), at a forget and at a start; only the archive a forget made stale and that cannot be
    rewritten is replaced, nothing older is pruned, and the forget says so."""
    import sys
    from pathlib import Path
    from neuroscifi.instance import governance
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from _seed import add
    db, path = individual
    folder = tmp_path / "cps"
    with store.write(db):
        add(db, "e1", recorded_at=T0)
        add(db, "e2", recorded_at=T0, expires_at=T0 + 20 * DAY)
    history = [checkpoints.create(db, path, folder, T0 + i * DAY)["id"] for i in range(1, 10)]     # nine, more than 7
    governance.sweep(db, T0 + 25 * DAY)                                                           # a routine expiry
    assert {r["status"] for r in checkpoints.listing(db)} == {"stale"}
    forgetting.settle(db, T0 + 25 * DAY + 1)                                         # as at a start
    assert [r["status"] for r in checkpoints.listing(db)] == ["stale"] * 9           # a start changes nothing of them
    # a forget: the archive a forget made stale and a rewrite cannot fix is replaced (the expiry's log is in it too);
    # an archive an expiry made stale after what is forgotten holds it as well and goes with it; the older ones stay
    told = say(db, CAR, "Nice.", T0 + 28 * DAY)
    with store.write(db):
        add(db, "e3", recorded_at=T0 + 28 * DAY, expires_at=T0 + 29 * DAY)
    after = checkpoints.create(db, path, folder, T0 + 28 * DAY + 1)["id"]
    governance.sweep(db, T0 + 30 * DAY)
    out = forgetting.forget(db, "exchange", told, T0 + 31 * DAY)
    assert out["checkpoints_replaced"] == [after] and "replaced by a new one" in out["said"]
    assert hits(db, "Quillo") == 0 and {r["id"]: r["status"] for r in checkpoints.listing(db)}[after] == "deleted"
    assert all(r["status"] == "stale" for r in checkpoints.listing(db) if r["id"] in history)


def test_a_research_forget_killed_between_its_two_steps_is_finished_at_the_next_start(individual, monkeypatch):
    """Day 1 review of package 1, finding 8: the later exchanges go in one step, the research in the next; a forget
    killed between them is finished by the next start (forgetting.settle, as the console, Pocket and voice call it)."""
    from neuroscifi.instance import governance
    from neuroscifi.webcortex import orchestrator, state
    db, _ = individual
    state.set_config(db, {"enabled": True}, T0)
    task = orchestrator.submit(db, "How old is the Brellow stone bridge?", T0, origin="console")["id"]
    repeat = say(db, "the Brellow stone bridge looked old today", "It is very old.", T0 + DAY)
    real = governance.forget_research

    def killed(db, target, now):
        raise KeyboardInterrupt
    monkeypatch.setattr(governance, "forget_research", killed)
    with pytest.raises(KeyboardInterrupt):
        forgetting.forget(db, "research", task, T0 + 2 * DAY)
    monkeypatch.setattr(governance, "forget_research", real)
    assert repeat not in ids(db) and db.execute("SELECT 1 FROM web_tasks WHERE id=?", (task,)).fetchone()
    forgetting.settle(db, T0 + 3 * DAY)                                              # the next start
    assert db.execute("SELECT 1 FROM web_tasks WHERE id=?", (task,)).fetchone() is None
    assert forgetting.settle(db, T0 + 4 * DAY) == {}                                 # finished once


def test_the_pocket_start_finishes_an_interrupted_forget(individual, tmp_path, capsys):
    """Item 4: Pocket (and voice, which runs inside the console and Pocket) finishes a forget killed before it rewrote
    its archives, as the console does at its start."""
    from neuroscifi.pocket import server as bridge
    db, path = individual
    told, *_ = days_of_talk(db)
    checkpoints.create(db, path, tmp_path / "cps", T0 + 5 * DAY)
    with store.write(db):          # what a killed forget leaves: its rows gone, the archive stale
        dstore._drop(db, [told], (), T0 + 6 * DAY)
        db.execute("UPDATE checkpoints SET status='stale'")
        db.execute("INSERT INTO deletion_log(target_kind,target_id,requested_at,effects) VALUES(?,?,?,?)",
                   (dstore.DELETION_KIND, told, T0 + 6 * DAY, '{"checkpoints_stale": [1]}'))

    def stop(server):
        raise KeyboardInterrupt
    bridge.main(["--db", str(tmp_path / "p.sqlite"), "--port", "0", "--instance-db", str(path)], started=stop)
    capsys.readouterr()
    assert hits(db, "drive a 2015") == 0 and checkpoints.listing(db)[0]["status"] == "valid"


def test_a_conversation_forget_killed_before_it_named_the_archives_is_finished_at_the_next_start(individual, tmp_path,
                                                                                               monkeypatch):
    """N6 (Day 1 re-review): an exchange forget killed after its own transaction but before reach() left the words in
    an archive an expiry had made stale. The owed step is recorded in that transaction; the next start finishes it."""
    import sys
    from pathlib import Path
    from neuroscifi.instance import governance
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from _seed import add
    db, path = individual
    told = say(db, CAR, "Nice.", T0)
    with store.write(db):
        add(db, "e1", recorded_at=T0, expires_at=T0 + DAY)
    held = checkpoints.create(db, path, tmp_path / "cps", T0 + 60)["id"]
    governance.sweep(db, T0 + 2 * DAY)                                   # stale by an expiry; it holds the exchange
    real = forgetting.reach

    def killed(*a, **k):
        raise KeyboardInterrupt
    monkeypatch.setattr(forgetting, "reach", killed)
    with pytest.raises(KeyboardInterrupt):
        forgetting.forget(db, "exchange", told, T0 + 3 * DAY)
    monkeypatch.setattr(forgetting, "reach", real)
    forgetting.settle(db, T0 + 4 * DAY)                                  # the next start
    assert {r["id"]: r["status"] for r in checkpoints.listing(db)}[held] == "deleted"
    assert forgetting.settle(db, T0 + 5 * DAY) == {}


def test_a_forgotten_health_fact_takes_the_replies_that_name_a_form_of_it(individual):
    """H6 (Day 1 re-review): after forgetting "i have type 2 diabetes" the reply "As a diabetic, …" stayed."""
    db, _ = individual
    told = say(db, "i have type 2 diabetes", "Thanks for telling me.", T0)
    say(db, "any dinner ideas?", "As a diabetic, go easy on rice and bread; lentils work well.", T0 + 60)
    say(db, "Is Friday a bank holiday?", "Not this year.", T0 + 120)
    out = forgetting.forget(db, "exchange", told, T0 + 180)
    left = [r[0] for r in db.execute("SELECT said FROM dialogue_turns")]
    assert left == ["Is Friday a bank holiday?"] and "any dinner ideas?" in out["said"]
    assert hits(db, "diabet") == 0

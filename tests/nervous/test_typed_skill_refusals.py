"""What a skill must not do or learn (the independent review of the typed route, CONTINUAL L21): a wording the owner took
back never returns by later lessons; a result of another kind than the request names teaches nothing (the kind itself is in
the goal: test_typed_skill_kinds.py); a request that says one of its values twice, or asks for no folder in so many words,
is left to the model; uses that end unverified again and
again stop a skill; and the forget of a source leaves the lineage an earlier version, or free to learn again. A scripted
model plays the model."""
import json

import pytest

from nervous_typedkit import (FOLDERS, PAIRS, Person, absent, exists, folder, make, move, plan_folder, renaming, there,
                              write)
from neuroscifi.instance import checkpoints, governance, learning_gate as gate, store
from neuroscifi.nervous import consolidate, intent, loop, record, skills

RENAMES = [renaming(a, b) for a, b in PAIRS]
MAKES = [folder(name) for name in FOLDERS]
UNWANTED = "Please rename the file {} to {}"
WANTED = "Now rename {} to {}"


@pytest.fixture
def me(tmp_path):
    person = Person(tmp_path)
    yield person
    person.db.close()


def _active(me):
    return [r["version"] for r in record.skills(me.db, state="active")]


def _second(me, said=UNWANTED):
    """(the skill for RENAMES, the skill for the words `said`, the three tasks that taught it)."""
    first = me.learn(RENAMES)
    taught = [me.ask(*renaming(f"a1{n}.txt", f"b1{n}.txt", said)) for n in range(3)]
    assert [(t.outcome, t.fired) for t in taught] == [("verified", False)] * 3
    me.sleep("cycle-2")
    (row,) = [r for r in record.skills(me.db, state="active") if r["id"] != first["id"]]
    assert row["lineage"] != first["lineage"] and me.skill(first)["state"] == "active"
    assert set(record.skill_sources(me.db, row["id"])) == {t.episode["id"] for t in taught}
    return first, row, taught


def _two_versions(me):
    """(version 1, version 2, the task that taught it): a rename skill that grew by one kind of name, in its own words."""
    first = me.learn(RENAMES)
    taught = me.ask(*renaming("a1.md", "b1.md"))
    assert taught.outcome == "verified" and not taught.fired
    me.sleep("cycle-2")
    (row,) = record.skills(me.db, state="active")
    assert row["version"] == 2 and taught.episode["id"] in row["body"]["sources"]
    return first, row, taught


def _lessons(me, name, said, count=3):
    """The same words asked `count` times, each done by the model."""
    done = [me.ask(*renaming(f"{name}{n}.txt", f"{name}{n}-new.txt", said)) for n in range(count)]
    assert [(d.outcome, d.fired) for d in done] == [("verified", False)] * count
    return done


def _marks(db):
    return {t.split(".")[2] for t, _d in json.loads(gate.held(db).get(gate.REFUSED) or "[]") if t.count(".") == 2}


# ---- what the owner took back (finding 1a) ---------------------------------------------------------------------------

def test_a_wording_the_owner_rolled_back_never_returns_by_later_lessons(me):
    first, second, taught = _second(me)
    assert me.ask(*renaming("a2.txt", "b2.txt", UNWANTED)[:3], []).fired
    assert skills.rollback(me.db, second["id"], me.clock())["restored"] is None
    _lessons(me, "u", UNWANTED)                                              # done by the model, and verified again
    _lessons(me, "w", WANTED)
    me.sleep("cycle-3")
    (third,) = [r for r in record.skills(me.db, state="active") if r["id"] != first["id"]]
    assert not {t.episode["id"] for t in taught} & set(record.skill_sources(me.db, third["id"]))
    out = me.ask(*renaming("a5.txt", "b5.txt", UNWANTED))
    assert not out.fired and sorted(out.quiet) == sorted(("near_match", r["id"], "words") for r in (first, third))
    assert me.ask(*renaming("a6.txt", "b6.txt", WANTED)[:3], []).fired       # what else was asked is learned
    assert me.ask(*renaming("a7.txt", "b7.txt")[:3], []).fired


def test_a_version_waiting_with_a_source_the_owner_took_back_is_not_put_in_use(me):
    first, second, _taught = _second(me)
    assert me.ask(*renaming("a2.md", "b2.md", UNWANTED)).outcome == "verified"       # a new kind of name
    me.clock.advance(60)
    for step in ("nervous.induce", "nervous.trial.1", "nervous.trial.2", "nervous.trial.3"):
        consolidate.sleep_step(me.db, "cycle-3", step, me.clock())
    (third,) = record.skills(me.db, state="eligible")
    assert (third["lineage"], third["version"]) == (second["lineage"], 2)
    skills.rollback(me.db, second["id"], me.clock())
    assert skills.promote_validated(me.db, me.clock()) == []
    me.sleep("cycle-4")
    assert me.skill(third)["state"] == "eligible" and me.skill(first)["state"] == "active"
    assert skills.promote(me.db, third["id"], me.clock())["active"] == third["id"]       # the owner still may


def test_a_wording_asked_once_among_the_first_lessons_is_no_part_of_the_skill(me):
    """Neither a source nor held back for its trials: a skill is drawn from one wording."""
    odd = me.ask(*renaming("a1.txt", "b1.txt", UNWANTED))
    first = me.learn(RENAMES)
    assert odd.outcome == "verified" and odd.episode["id"] not in record.skill_sources(me.db, first["id"])
    assert me.ask(*renaming("a2.txt", "b2.txt", UNWANTED)).outcome == "verified"
    me.sleep("cycle-2")
    assert [r["id"] for r in record.skills(me.db)] == [first["id"]]
    assert not me.ask(*renaming("a4.txt", "b4.txt", UNWANTED)).fired
    assert me.ask(*renaming("a5.txt", "b5.txt")[:3], []).fired


@pytest.mark.parametrize("act", ["rollback", "undo", "retire"])
def test_the_owner_taking_a_version_back_marks_what_only_it_had(me, act):
    _first, second, taught = _second(me)
    {"rollback": lambda: skills.rollback(me.db, second["id"], me.clock()),
     "undo": lambda: gate.undo(me.db, second["id"], me.clock()),
     "retire": lambda: skills.retire(me.db, second["id"], me.clock())}[act]()
    assert _marks(me.db) == {t.episode["id"] for t in taught}


def test_a_version_that_failed_marks_nothing(me):
    _first, second, _taught = _second(me)
    skills.demote(me.db, second["id"], me.clock(), reason="live_failure", restore=True)
    assert _marks(me.db) == set()


def test_a_mark_is_carried_by_a_restore_and_goes_with_its_episode(me, tmp_path):
    _first, second, taught = _second(me)
    archive = checkpoints.create(me.db, me.path, tmp_path / "cps", me.clock())["id"]
    skills.rollback(me.db, second["id"], me.clock())
    later = checkpoints.create(me.db, me.path, tmp_path / "cps", me.clock() + 1)["id"]
    mark = taught[0].episode["id"]

    def copied(which, name):
        checkpoints.restore(me.db, which, tmp_path / name, me.clock() + 100)
        copy = store.open_existing(tmp_path / name)
        try:
            return _marks(copy)
        finally:
            copy.close()
    assert mark in copied(archive, "a.sqlite")
    governance.forget_research(me.db, taught[0].task, me.clock())
    assert mark not in _marks(me.db)
    assert mark not in copied(later, "b.sqlite")                   # nor brought back by an archive that held it


@pytest.mark.parametrize("holds", ["the lessons and the skill", "the lessons", "none of it"])
def test_a_skill_for_other_words_taken_back_after_the_archive_never_returns_by_itself_in_the_copy(me, tmp_path, holds):
    """The skill for a further wording has a lineage named after its newest lesson, so the refusal of that lineage does
    not name the one the same words would get in a copy without those lessons (`none of it`)."""
    first = me.learn(RENAMES)
    archives = {}

    def archive(name):
        archives[name] = checkpoints.create(me.db, me.path, tmp_path / "cps", me.clock())["id"]
    archive("none of it")
    _lessons(me, "u", UNWANTED)
    archive("the lessons")
    me.sleep("cycle-2")
    (second,) = [r for r in record.skills(me.db, state="active") if r["id"] != first["id"]]
    archive("the lessons and the skill")
    gate.undo(me.db, second["id"], me.clock())
    checkpoints.restore(me.db, archives[holds], tmp_path / "copy.sqlite", me.clock() + 100)
    me.db.close()
    me.path = tmp_path / "copy.sqlite"
    me.db = store.open_existing(me.path)
    me.clock.advance(200)
    _lessons(me, "w", UNWANTED)
    me.sleep("cycle-3")
    me.sleep("cycle-4")
    assert [r["id"] for r in record.skills(me.db, state="active")] == [first["id"]]
    assert not me.ask(*renaming("a5.txt", "b5.txt", UNWANTED)).fired
    assert me.ask(*renaming("a6.txt", "b6.txt")[:3], []).fired
    waiting = record.skills(me.db, state="eligible")
    assert len(waiting) == (holds == "none of it")
    for row in waiting:                                                      # the owner still may
        assert skills.promote(me.db, row["id"], me.clock())["active"] == row["id"]


# ---- the kind the request names (finding 1b) --------------------------------------------------------------------------

@pytest.mark.parametrize("interface", ["typed", "plan"])
def test_a_folder_made_where_a_file_was_asked_teaches_nothing(me, interface):
    """The task itself still ends `verified`: `file_exists` is true of a folder (the known defect, owner decision D-C5)."""
    row = me.learn(MAKES)
    said = "Create a file named {}"
    for name in ("letters", "bills", "maps"):
        out = me.ask(*folder(name, said, exists)) if interface == "typed" else \
            me.ask_plan(*plan_folder(name, said, exists))
        assert (me.ws / name).is_dir() and not out.fired and out.outcome == "verified"
    me.sleep("cycle-2")
    assert not me.ask(*folder("memo", said, exists)).fired and _active(me) == [row["version"]]


def test_a_file_made_where_a_folder_was_asked_is_not_verified(me):
    out = me.ask("Move notes to new and make it a folder named new", ["notes"], [there("new"), absent("notes")],
                 [move("notes", "new")])
    assert (me.ws / "new").is_file() and out.outcome == "failed"


@pytest.mark.parametrize("said, files, goal, calls", [
    ("Rename the file a.txt to b.txt", ["a.txt"], [exists("b.txt"), absent("a.txt")], [move("a.txt", "b.txt")]),
    ("Move notes.txt to the folder archive", ["notes.txt", "archive/a.md"],
     [exists("archive/notes.txt"), absent("notes.txt")], [move("notes.txt", "archive/notes.txt")]),
    ("Move the file notes.txt into archive", ["notes.txt", "archive/a.md"],
     [exists("archive/notes.txt"), absent("notes.txt")], [move("notes.txt", "archive/notes.txt")]),
    ("Create a folder named archive and move the file notes.txt there", ["notes.txt"],
     [there("archive"), exists("archive/notes.txt"), absent("notes.txt")],
     [make("archive"), move("notes.txt", "archive/notes.txt")]),
])
def test_a_kind_word_for_another_name_takes_no_verified_task_away(me, said, files, goal, calls):
    out = me.ask(said, files, goal, calls)
    assert out.outcome == "verified", out.events


@pytest.mark.parametrize("path, said, kinds", [
    ("letters", "Create a file named letters", {"file"}),
    ("letters", "Create a File called \"letters\".", {"file"}),
    ("letters", "Make a directory and call it letters", {"folder"}),
    ("letters", "Tidy the letters folder", {"folder"}),
    ("reports/memo", "Create a file named memo in the folder reports", {"file"}),
    ("reports", "Create a file named memo in the folder reports", {"folder"}),
    ("c", "Create the folders a, b and c", {"folder"}),
    ("file", "Create a file named file", {"file"}),
    ("file", "Create a folder named file", {"folder"}),
    ("letters", "Create a file named letters.txt", set()),
    ("letters", "Create a profile letters", set()),
    ("archive", "Move the file notes.txt and archive to backup", set()),
    ("docs", "Move the docs files to old", set()),
    ("notes.txt", "Create notes.txt in this folder", set()),
    ("reports", "File reports in archive", set()),
])
def test_the_kind_a_request_names_a_path_as(path, said, kinds):
    assert intent.kinds_said(path, said) == kinds


# ---- a value said twice (finding 2), no word for a folder (finding 3) ---------------------------------------------------

def test_a_name_that_is_also_the_word_for_the_kind_is_never_matched(me):
    row = me.learn([*MAKES, folder("folder")])
    out = me.ask("Create a file named file", [], [exists("file")], [write("file", "")])
    assert not out.fired and (me.ws / "file").is_file() and me.uses(row) == (0, 0)


def test_a_request_or_a_source_that_says_a_value_twice_admits_nothing(me):
    row = me.learn(MAKES)
    assert not me.ask(*folder("folder")).fired and me.uses(row) == (0, 0)
    assert skills.masked("Create a folder named folder", {"p1": "folder"}) is None
    assert skills.masked("Rename a.txt to b.txt", {"p1": "a.txt", "p2": "a.txt"}) is not None
    twice = [folder(x, "Create a folder named {0} and check the folder {0}") for x in ("bills", "maps", "songs")]
    for ask in twice:
        me.ask(*ask)
    me.sleep("cycle-2")
    assert not me.ask(*folder("films", "Create a folder named {0} and check the folder {0}")).fired


@pytest.mark.parametrize("name", ["LICENSE", "Makefile"])
@pytest.mark.parametrize("interface", ["typed", "plan"])
def test_a_skill_that_makes_a_folder_needs_the_word_for_one(me, interface, name):
    for x in FOLDERS:
        done = me.ask(*folder(x, "Create {}")) if interface == "typed" else me.ask_plan(*plan_folder(x, "Create {}"))
        assert done.outcome == "verified"
    me.sleep()
    (row,) = record.skills(me.db, state="active")
    said = f"Create {name}"
    out = me.ask(said, [], [there(name)], [write(name, "")]) if interface == "typed" else \
        me.ask_plan(*plan_folder(name, "Create {}")[:3])
    assert not out.fired and not (me.ws / name).is_dir() and me.uses(row) == (0, 0)
    assert out.quiet == [("near_match", row["id"], "words")]


# ---- uses that end unverified (finding 4) -------------------------------------------------------------------------------

def test_uses_that_keep_ending_unverified_stop_the_skill(me, monkeypatch):
    first, second, _taught = _two_versions(me)
    real, say = loop.verify.uncovered, []
    monkeypatch.setattr(loop.verify, "uncovered", lambda *a, **k: say or real(*a, **k))

    def use(n, parts):
        say[:] = parts
        out = me.ask(*renaming(f"x{n}.txt", f"y{n}.txt")[:3], [])
        assert out.fired and out.outcome == ("unverified" if parts else "verified")
    use(1, ["a part"])
    use(2, [])                                              # a verified use ends the row
    use(3, ["a part"])
    assert me.skill(second)["state"] == "active" and skills.DEMOTE_STREAK == 2
    assert me.uses(second) == (1, 0) and me.skill(second)["live_streak_failed"] == 0      # counted on their own
    use(4, ["a part"])
    assert (me.skill(second)["state"], me.skill(second)["reason"]) == ("rolled_back", "live_failure")
    assert me.skill(first)["state"] == "superseded" and me.uses(second) == (1, 0)     # the same body: it would fail again


# ---- the forget of a source (finding 5) -----------------------------------------------------------------------------------

def test_forgetting_what_a_version_grew_by_returns_the_version_before_it(me):
    first, second, taught = _two_versions(me)
    governance.forget_research(me.db, taught.task, me.clock())
    assert me.skill(second)["reason"] == "source_forgotten"
    assert (me.skill(first)["state"], me.skill(first)["reason"]) == ("active", "restored_by_rollback")
    assert me.ask(*renaming("a2.txt", "b2.txt")[:3], []).fired
    assert not me.ask(*renaming("a3.md", "b3.md")).fired


def test_a_lineage_whose_only_version_was_forgotten_can_be_learned_again(me):
    first = me.learn(RENAMES)
    source = record.episode(me.db, first["body"]["sources"][0])
    governance.forget_research(me.db, source["task_id"], me.clock())
    assert _active(me) == []
    assert me.ask(*renaming("a1.txt", "b1.txt")).outcome == "verified"
    me.sleep("cycle-2")
    (row,) = record.skills(me.db, state="active")
    assert row["version"] == 2 and row["body_digest"] == first["body_digest"]
    assert me.ask(*renaming("a2.txt", "b2.txt")[:3], []).fired


def test_what_the_owner_stopped_does_not_return_by_a_forget(me):
    first, second, taught = _two_versions(me)
    skills.demote(me.db, second["id"], me.clock())                        # stopped, and no version put back
    governance.forget_research(me.db, taught.task, me.clock())
    assert me.skill(second)["reason"] == "source_forgotten" and me.skill(first)["state"] == "superseded"
    for n in range(3):
        assert me.ask(*renaming(f"a{n}.txt", f"b{n}.txt")).outcome == "verified"
    me.sleep("cycle-3")
    assert _active(me) == [] and len(record.skills(me.db)) == 2


def test_after_a_rollback_a_forget_leaves_the_lineage_free_but_not_the_wording_taken_back(me):
    first, second, _taught = _second(me)
    skills.rollback(me.db, second["id"], me.clock())
    source = record.episode(me.db, first["body"]["sources"][0])
    governance.forget_research(me.db, source["task_id"], me.clock())       # the version in use loses its source
    assert _active(me) == []
    _lessons(me, "u", UNWANTED)
    _lessons(me, "w", WANTED)
    me.sleep("cycle-3")
    (row,) = record.skills(me.db, state="active")
    assert row["lineage"] == first["lineage"]
    assert me.ask(*renaming("c1.txt", "d1.txt", WANTED)[:3], []).fired
    assert not me.ask(*renaming("c2.txt", "d2.txt", UNWANTED)).fired

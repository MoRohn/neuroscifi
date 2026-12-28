"""The kind of thing a skill makes is in the goal, never read from words (the second review of the typed route, CONTINUAL
L23): `folder_exists` is true of a folder only; a skill that makes a folder is learned from, and used for, goals that say
so; words can only keep a skill quiet, never take a verdict away. And what the owner took back stays away by its wording,
the owner's later promotion wins, and a version put back starts its row of unverified uses again. A scripted model plays
the model."""
from types import SimpleNamespace

import pytest

from nervous_typedkit import (FOLDERS, PAIRS, Person, absent, exists, folder, make, move, plan_folder, renaming, there,
                              write)
from neuroscifi.instance import governance
from neuroscifi.nervous import config, consolidate, loop, record, skills, typed, verify
from neuroscifi.nervous import predicates as pr

RENAMES = [renaming(a, b) for a, b in PAIRS]
UNWANTED = "Please rename the file {} to {}"
WANTED = "Now rename {} to {}"


def folders(said, goal=there, names=FOLDERS):
    return [folder(n, said, goal) for n in names]


@pytest.fixture
def me(tmp_path):
    person = Person(tmp_path)
    yield person
    person.db.close()


def _reflexes(me, on):
    with record.transaction(me.db):
        config.write_row(me.db, config.NervousConfig(reflexes=on), me.clock(), by="owner_cli")


def _taught(me, asks, cycle="cycle-1"):
    done = [me.ask(*a) for a in asks]
    me.sleep(cycle)
    return done


# ---- the kind is in the goal ----------------------------------------------------------------------------------------------

def test_folder_exists_is_true_of_a_folder_only_wherever_a_check_is_known(tmp_path):
    (tmp_path / "d").mkdir()
    (tmp_path / "f").write_text("x")
    (tmp_path / "l").symlink_to(tmp_path / "d")
    read = verify.read_files(str(tmp_path), ["d", "f", "l", "gone"])
    listed = SimpleNamespace(facts={"files": {"d": "dir", "f": "0" * 64, "l": "link"}}, entities=(), text=())
    for files in (read, None):
        got = {n: verify.evaluate(there(n), None, listed, files=files) for n in ("d", "f", "l", "gone")}
        assert got == {"d": "pass", "f": "fail", "l": "fail" if files is None else "unknown", "gone": "fail"}
        assert verify.evaluate(exists("d"), None, listed, files=files) == "pass"           # unchanged for ordinary tasks
    for kind in ("files", "terminal"):
        assert typed.goal_faults([there("reports")], "Create a folder named reports", kind) == []
        assert typed.goal_faults([there("other")], "Create a folder named reports", kind)
        assert "- folder_exists(path: relpath)" in pr.grammar(typed.GOAL_NAMES[kind])
    assert "- folder_exists(path: relpath)" in loop.PLAN_SYSTEM
    assert verify.uncovered("Create a new folder named reports", [there("reports")]) == []


@pytest.mark.parametrize("interface", ["typed", "plan"])
def test_a_folder_is_learned_and_made_only_for_goals_that_say_a_folder(me, interface):
    def ask(name, goal, does=True):
        if interface == "typed":
            said, files, checks, calls = folder(name, goal=goal)
            return me.ask(said, files, checks, calls if does else [])
        said, files, plan, turns = plan_folder(name, goal=goal)
        return me.ask_plan(said, files, plan, turns if does else ())
    for name in FOLDERS:
        assert ask(name, exists).outcome == "verified"              # as before; it teaches no skill
    me.sleep()
    assert record.skills(me.db) == []
    for name in ("bills", "maps", "songs"):
        assert ask(name, there).outcome == "verified"
    me.sleep("cycle-2")
    (row,) = record.skills(me.db, state="active")
    assert row["body"]["post"] == [there("{p1}")]
    assert not ask("films", exists).fired and me.uses(row) == (0, 0)
    out = ask("plays", there, does=False)
    assert out.fired and out.outcome == "verified" and (me.ws / "plays").is_dir() and me.uses(row) == (1, 0)


def test_a_folder_skill_learned_before_the_kind_was_in_the_goal_stays_quiet(me):
    row = me.learn(folders("Create a folder named {}"))
    old = skills.propose(me.db, dict(row["body"], post=[exists("{p1}")]), me.clock())     # as a build before this one did
    record.move_skill(me.db, old, "proposed", "eligible", "trials_passed", me.clock())
    skills.promote(me.db, old, me.clock())
    for n, goal in enumerate((exists, there)):
        assert not me.ask(*folder(f"films{n}", goal=goal)).fired
        assert not me.ask_plan(*plan_folder(f"plays{n}", goal=goal)).fired
    now = record.skill(me.db, old)
    assert now["state"] == "active" and me.uses(now) == (0, 0)


def test_a_folder_the_goal_does_not_name_teaches_no_skill(me):
    """The folder is made on the way: nothing in the goal says what it is."""
    for n in range(3):
        out = me.ask(f"Move a{n}.txt into the new folder box{n}", [f"a{n}.txt"],
                     [exists(f"box{n}/a{n}.txt"), absent(f"a{n}.txt")],
                     [make(f"box{n}"), move(f"a{n}.txt", f"box{n}/a{n}.txt")])
        assert out.outcome == "verified", out.events
    me.sleep()
    assert record.skills(me.db) == []


def test_a_moved_folder_is_learned_only_when_the_goal_says_a_folder(me):
    def moving(src, dst, goal):
        return f"Rename {src} to {dst}", [f"{src}/a.md"], [goal(dst), absent(src)], [move(src, dst)]
    for n in range(3):
        assert me.ask(*moving(f"a{n}", f"b{n}", exists)).outcome == "verified"
    me.sleep()
    assert record.skills(me.db) == []
    _taught(me, [moving(f"c{n}", f"d{n}", there) for n in range(3)], "cycle-2")
    (row,) = record.skills(me.db)                   # its trials are another matter: what the folder holds moves too
    assert there("{p2}") in row["body"]["post"]


def test_a_skill_that_writes_a_file_is_used_only_for_a_goal_that_says_a_file():
    body = {"steps": [{"i": 0, "how": "write", "expect": [], "target": None, "value": None}], "post": [exists("{p1}")]}
    source, bound = [{"own": {"p1": "a.txt"}, "files": [{"a.txt": "0" * 64}, {}]}], {"p1": "b.txt"}
    assert skills._of_kind(body, source, [exists("b.txt")], bound)
    for goal in ([there("b.txt")], [], [exists("c.txt")], [exists("b.txt"), there("b.txt")]):
        assert not skills._of_kind(body, source, goal, bound), goal
    was_a_folder = [{"own": {"p1": "a"}, "files": [{"a": "dir"}, {}]}]
    assert not skills._of_kind(body, was_a_folder, [exists("b.txt")], bound)


def test_a_use_whose_result_is_of_another_kind_is_a_failure_of_the_skill(me, monkeypatch):
    """The goal's own `file_exists` holds of a folder; the skill's does not."""
    row = me.learn(RENAMES)
    real = loop.Loop.check_goal

    def swapped(self, extra=()):
        if extra:
            (me.ws / "new.txt").unlink()
            (me.ws / "new.txt").mkdir()
        return real(self, extra)
    monkeypatch.setattr(loop.Loop, "check_goal", swapped)
    out = me.ask(*renaming("old.txt", "new.txt")[:3], [])
    assert out.fired and (me.ws / "new.txt").is_dir() and me.uses(row) == (0, 1)
    assert [d["stopped"] for _k, d in out.events if d.get("phase") == "reflex" and "stopped" in d] == ["post"]


# ---- finding 1: a folder word that stands with another name ------------------------------------------------------------

@pytest.mark.parametrize("goal", [exists, there])
@pytest.mark.parametrize("said", ["Create {} in this folder", "Create {} as a file in this folder"])
def test_a_folder_word_about_another_thing_lets_no_skill_make_a_folder(me, said, goal):
    _taught(me, folders(said, goal))
    out = me.ask(said.format("LICENSE"), [], [goal("LICENSE")], [write("LICENSE", "")])
    assert not out.fired and (me.ws / "LICENSE").is_file()


def test_one_wrong_first_lesson_does_not_widen_a_skill_that_makes_folders(me):
    _taught(me, folders("Create a folder named {}", exists))
    said = "Create {} as a file in this folder"
    assert me.ask(*folders(said, exists, ["bills"])[0]).outcome == "verified"        # the known defect of `file_exists`
    me.sleep("cycle-2")
    assert not me.ask(said.format("LICENSE"), [], [exists("LICENSE")], [write("LICENSE", "")]).fired
    assert (me.ws / "LICENSE").is_file()


# ---- finding 2: words never take a verdict away -------------------------------------------------------------------------

@pytest.mark.parametrize("said, files, goal, calls", [
    ("Please file invoices in archive", ["invoices/a.md", "archive/b.md"],
     [exists("archive/invoices"), absent("invoices")], [move("invoices", "archive/invoices")]),
    ("Create the folders drafts, final and notes.txt", [], [exists("drafts"), exists("final"), exists("notes.txt")],
     [make("drafts"), make("final"), write("notes.txt", "")]),
    ("Create a folder named after the file notes", ["notes.txt"], [exists("notes")], [make("notes")]),
])
def test_the_words_of_a_request_never_take_a_verified_task_away(me, said, files, goal, calls):
    out = me.ask(said, files, goal, calls)
    assert "other_kind" not in str(out.events)
    if "named after" not in said:                   # "after" is a word no check covers, whatever the kind
        assert out.outcome == "verified", out.events


# ---- finding 3: a removal follows its wording -----------------------------------------------------------------------------

def _second(me):
    """(version 1, version 2, what taught it): a rename skill that grew by the wording UNWANTED."""
    first = me.learn(RENAMES)
    taught = me.ask(*renaming("a1.txt", "b1.txt", UNWANTED))
    me.sleep("cycle-2")
    (row,) = record.skills(me.db, state="active")
    assert row["version"] == 2 and taught.episode["id"] in row["body"]["sources"]
    return first, row, taught


@pytest.mark.parametrize("again", ["after the rollback", "before the rollback", "seen by a night"])
def test_forgetting_the_task_that_taught_a_removed_wording_does_not_bring_it_back(me, again):
    _first, second, taught = _second(me)
    if again == "before the rollback":
        _reflexes(me, False)
        assert me.ask(*renaming("a2.txt", "b2.txt", UNWANTED)).outcome == "verified"
        _reflexes(me, True)
    skills.rollback(me.db, second["id"], me.clock())
    if again != "before the rollback":
        assert me.ask(*renaming("a2.txt", "b2.txt", UNWANTED)).outcome == "verified"
    if again == "seen by a night":
        me.sleep("cycle-3")
    governance.forget_research(me.db, taught.task, me.clock())
    assert me.ask(*renaming("a4.txt", "b4.txt", WANTED)).outcome == "verified"
    me.sleep("cycle-4")
    (third,) = record.skills(me.db, state="active")
    assert me.ask(*renaming("a5.txt", "b5.txt", WANTED)[:3], []).fired and third["version"] == 3
    assert not me.ask(*renaming("a6.txt", "b6.txt", UNWANTED)).fired


@pytest.mark.parametrize("when", ["rollback", "retire", "night"])
def test_the_refusal_reaches_every_task_asked_in_the_removed_words(me, when):
    _first, second, taught = _second(me)
    _reflexes(me, False)
    again = me.ask(*renaming("a2.txt", "b2.txt", UNWANTED)).episode["id"]
    other = me.ask(*renaming("a3.txt", "b3.txt", WANTED)).episode["id"]
    (skills.retire if when == "retire" else skills.rollback)(me.db, second["id"], me.clock())
    if when == "night":                             # a removal made before refusals followed the words
        record.allow_sources(me.db, second["lineage"], [again])
        me.sleep("cycle-3")
    refused = record.refused_sources(me.db, second["lineage"])
    assert {again, taught.episode["id"]} <= refused and other not in refused


# ---- finding 4: the owner's later act wins ---------------------------------------------------------------------------------

def test_what_the_owner_promotes_after_a_rollback_is_not_undone_by_growth(me):
    _first, second, _taught = _second(me)
    assert me.ask(*renaming("a2.txt", "b2.txt", WANTED)).outcome == "verified"
    me.clock.advance(60)
    for step in ("nervous.induce", "nervous.trial.1", "nervous.trial.2", "nervous.trial.3"):
        consolidate.sleep_step(me.db, "cycle-3", step, me.clock())
    (third,) = record.skills(me.db, state="eligible")
    skills.rollback(me.db, second["id"], me.clock())
    skills.promote(me.db, third["id"], me.clock())
    assert me.ask(*renaming("a3.txt", "b3.txt", UNWANTED)[:3], []).fired
    assert me.ask(*renaming("a4.txt", "b4.txt", "Kindly rename {} to {}")).outcome == "verified"
    me.sleep("cycle-4")
    (fourth,) = record.skills(me.db, state="active")
    assert fourth["version"] == 4
    for n, said in enumerate(("Kindly rename {} to {}", UNWANTED, WANTED)):
        assert me.ask(*renaming(f"c{n}.txt", f"d{n}.txt", said)[:3], []).fired, said


# ---- finding 5: the row of unverified uses ----------------------------------------------------------------------------------

def _unverified(me, monkeypatch, n):
    with monkeypatch.context() as m:
        m.setattr(loop.verify, "uncovered", lambda *_a, **_k: ["a part"])
        out = me.ask(*renaming(f"x{n}.txt", f"y{n}.txt")[:3], [])
    assert out.fired and out.outcome == "unverified"


@pytest.mark.parametrize("back", ["rollback", "forget"])
def test_a_version_put_back_starts_its_row_of_unverified_uses_again(me, monkeypatch, back):
    first = me.learn(RENAMES)
    _unverified(me, monkeypatch, 1)
    taught = me.ask(*renaming("a1.txt", "b1.txt", UNWANTED))
    me.sleep("cycle-2")
    (second,) = record.skills(me.db, state="active")
    if back == "rollback":
        skills.rollback(me.db, second["id"], me.clock())
    else:
        governance.forget_research(me.db, taught.task, me.clock())
    assert me.skill(first)["state"] == "active"
    _unverified(me, monkeypatch, 2)
    assert me.skill(first)["state"] == "active"
    _unverified(me, monkeypatch, 3)
    assert me.skill(first)["state"] == "rolled_back"             # two in a row since it came back


def test_a_use_whose_place_could_not_be_compared_is_not_held_against_the_skill(me, monkeypatch):
    row = me.learn(RENAMES)
    monkeypatch.setattr(loop.Loop, "other_changes", lambda *_a, **_k: ([], "cut"))
    for n in range(3):
        out = me.ask(*renaming(f"x{n}.txt", f"y{n}.txt")[:3], [])
        assert out.fired and out.outcome == "unverified"
    assert me.skill(row)["state"] == "active" and me.uses(row) == (0, 0)

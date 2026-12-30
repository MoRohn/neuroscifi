"""A skill answers only the wordings it was induced from (the third review of the typed route, CONTINUAL L24, owner decision
D-C6): an ordinary task can end `verified` with a part of the request undone, so one verified task in new words teaches a
skill nothing. A wording is learned on its own, from `skill_k` lessons of its own, as a skill of its own, and the two do not
hold each other back. A scripted model plays the model."""
import pytest

from nervous_typedkit import FOLDERS, PAIRS, Person, folder, plan_folder, plan_rename, renaming, there, write
from neuroscifi.nervous import config, record, skills

RENAMES = [renaming(a, b) for a, b in PAIRS]
MAKES = [folder(name) for name in FOLDERS]
KINDLY = "Kindly rename {} to {}"


@pytest.fixture
def me(tmp_path):
    person = Person(tmp_path)
    yield person
    person.db.close()


def _lessons(me, name, said, count=3):
    done = [me.ask(*renaming(f"{name}{n}.txt", f"{name}{n}-new.txt", said)) for n in range(count)]
    assert [(d.outcome, d.fired) for d in done] == [("verified", False)] * count
    return done


# ---- finding 1: a half-done lesson ------------------------------------------------------------------------------------

HALF = ["Create a file in the folder {}", "Create a folder named {} with a file in it", "Create a file and a folder named {}",
        "Create a folder named {} and add an entry", "Rename {} to {} and delete it", "Rename {} to {} and create a file"]


@pytest.mark.parametrize("interface", ["typed", "plan"])
@pytest.mark.parametrize("said", HALF)
def test_a_half_done_lesson_teaches_no_skill_its_words(me, said, interface):
    """The model does half of the request once and the task ends `verified` (the known defect). The next request in those
    words is still the model's, which may do all of it."""
    makes = "Rename" not in said
    row = me.learn(MAKES if makes else RENAMES)
    wrong, second = (("wrong",), ("second",)) if makes else (("w1.txt", "w2.txt"), ("s1.txt", "s2.txt"))

    def ask(names, *more):
        if interface == "typed":
            text, files, goal, calls = (folder if makes else renaming)(*names, said)
            return me.ask(text, files, goal, [*calls, *more])
        _text, files, plan, turns = plan_folder(*names) if makes else plan_rename(*names)
        return me.ask_plan(said.format(*names), files, plan, turns)
    lesson = ask(wrong)
    assert lesson.outcome == "verified" and not lesson.fired
    me.sleep("cycle-2")
    out = ask(second, write("second/a.txt", "a")) if makes else ask(second)
    assert not out.fired and out.quiet == [("near_match", row["id"], "words")] and me.uses(row) == (0, 0)
    assert [r["id"] for r in record.skills(me.db)] == [row["id"]]
    assert lesson.episode["id"] not in record.skill_sources(me.db, row["id"])
    if makes and interface == "typed":
        assert (me.ws / "second" / "a.txt").is_file()       # the model did the part the skill would have left out


# ---- a wording of its own ------------------------------------------------------------------------------------------------

def test_a_new_wording_becomes_a_skill_of_its_own_from_its_own_lessons(me):
    first = me.learn(RENAMES)
    lessons = _lessons(me, "k", KINDLY, 2)
    me.sleep("cycle-2")
    assert len(record.skills(me.db)) == 1                                # two lessons are not enough
    lessons += _lessons(me, "l", KINDLY, 1)
    me.sleep("cycle-3")
    (own,) = [r for r in record.skills(me.db) if r["id"] != first["id"]]
    assert (own["state"], own["reason"], own["version"]) == ("active", "validated", 1)
    ids = [e.episode["id"] for e in reversed(lessons)]
    assert (own["body"]["sources"], own["body"]["held"]) == (ids[:2], ids[2:])
    kinds = [t["kind"] for t in record.trials(me.db, own["id"]) if t["passed"]]
    assert kinds.count("sandbox") >= config.NervousConfig().trial_variants and own["trials_failed"] == 0
    # two skills of one class and one procedure, kept apart by their words: neither holds the other back
    assert own["lineage"] != first["lineage"] and own["body_digest"] == first["body_digest"]
    assert me.skill(first)["state"] == "active"
    for n, (said, row) in enumerate(((KINDLY, own), ("Rename {} to {}", first), (KINDLY, own))):
        out = me.ask(*renaming(f"x{n}.txt", f"y{n}.txt", said)[:3], [])
        assert (out.outcome, out.episode["skill_id"], out.quiet) == ("verified", row["id"], [])
    text, files, plan, _turns = plan_rename("p.txt", "q.txt")
    assert me.ask_plan(text, files, plan).episode["skill_id"] == first["id"]
    assert me.ask_plan(KINDLY.format("p.txt", "q.txt"), files, plan).episode["skill_id"] == own["id"]
    me.sleep("cycle-4")
    assert len(record.skills(me.db)) == 2


def test_two_wordings_ready_in_one_night_are_both_learned(me):
    _lessons(me, "a", "Rename {} to {}")
    _lessons(me, "k", KINDLY)
    me.sleep()
    rows = record.skills(me.db)
    assert [r["state"] for r in rows] == ["active"] * 2 and len({r["lineage"] for r in rows}) == 2


def test_the_first_skill_of_a_class_takes_no_wording_from_a_single_lesson(me):
    """The same defect by another door: a half-done lesson among the first three."""
    said = HALF[0]
    for ask in (MAKES[0], folder("wrong", said), MAKES[1]):
        assert me.ask(*ask).outcome == "verified"
    me.sleep()
    assert record.skills(me.db) == []
    assert me.ask(*MAKES[2]).outcome == "verified"
    me.sleep("cycle-2")
    assert len(record.skills(me.db, state="active")) == 1
    assert not me.ask(*folder("second", said)).fired
    assert me.ask(*folder("films")[:3], []).fired


def test_stopping_one_of_two_wordings_leaves_the_other(me):
    first = me.learn(RENAMES)
    _lessons(me, "k", KINDLY)
    me.sleep("cycle-2")
    skills.rollback(me.db, first["id"], me.clock())
    _lessons(me, "a", "Rename {} to {}")
    me.sleep("cycle-3")
    assert me.ask(*renaming("a.txt", "b.txt", KINDLY)[:3], []).fired
    assert not me.ask(*renaming("c.txt", "d.txt")).fired


# ---- skills that grew before ---------------------------------------------------------------------------------------------

def test_a_skill_that_grew_before_answers_only_the_wordings_with_enough_lessons(me, monkeypatch):
    with monkeypatch.context() as m:
        m.setattr(skills, "WORDING_GROWTH", True)
        me.learn(RENAMES)
        taught = _lessons(me, "k", KINDLY, 1)
        me.sleep("cycle-2")
        (grown,) = record.skills(me.db, state="active")
        assert taught[0].episode["id"] in grown["body"]["sources"]
        assert me.ask(*renaming("a.txt", "b.txt", KINDLY)[:3], []).fired
    assert me.ask(*renaming("c.txt", "d.txt")[:3], []).fired
    out = me.ask(*renaming("e.txt", "f.txt", KINDLY))
    assert not out.fired and out.quiet == [("near_match", grown["id"], "words")]
    _lessons(me, "l", KINDLY, 1)                                          # the third lesson in these words
    me.sleep("cycle-3")
    own = me.ask(*renaming("g.txt", "h.txt", KINDLY)[:3], [])
    assert own.fired and own.episode["skill_id"] != grown["id"] and me.skill(grown)["state"] == "active"
    assert me.ask(*renaming("i.txt", "j.txt")[:3], []).episode["skill_id"] == grown["id"]


def test_a_grown_skill_keeps_every_wording_that_has_enough_lessons(me, monkeypatch):
    with monkeypatch.context() as m:
        m.setattr(skills, "WORDING_GROWTH", True)
        me.learn(RENAMES)
        _lessons(me, "k", KINDLY)
        me.sleep("cycle-2")
        (grown,) = record.skills(me.db, state="active")
    for n, said in enumerate(("Rename {} to {}", KINDLY)):
        assert me.ask(*renaming(f"x{n}.txt", f"y{n}.txt", said)[:3], []).episode["skill_id"] == grown["id"]


def test_the_next_version_of_a_grown_skill_is_for_one_wording(me, monkeypatch):
    """It takes no source of the other wording along; that one is learned again from its own lessons."""
    with monkeypatch.context() as m:
        m.setattr(skills, "WORDING_GROWTH", True)
        me.learn(RENAMES)
        taught = _lessons(me, "k", KINDLY)
        me.sleep("cycle-2")
    assert me.ask(*renaming("a.md", "b.md")).outcome == "verified"           # a new kind of name, in the first words
    me.sleep("cycle-3")
    (row,) = record.skills(me.db, state="active")
    assert row["version"] == 3 and not {t.episode["id"] for t in taught} & set(row["body"]["sources"])
    assert me.ask(*renaming("c.md", "d.md")[:3], []).fired
    assert not me.ask(*renaming("e.txt", "f.txt", KINDLY)).fired
    me.sleep("cycle-4")
    assert me.ask(*renaming("g.txt", "h.txt", KINDLY)[:3], []).fired
    assert me.skill(row)["state"] == "active"


def test_a_goal_in_other_words_is_never_answered_by_the_nearest_skill(me):
    me.learn(MAKES)
    out = me.ask("Create a folder called films", [], [there("films")], [])
    assert not out.fired and not (me.ws / "films").exists()

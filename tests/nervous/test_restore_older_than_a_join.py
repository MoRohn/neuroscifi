"""A restore from an archive older than a join of two skills, or than a newer version (CONTINUAL, spec 8.5; AMENDMENTS B4): a
skill made after the archive is not in it, and what it replaced is not put back in use, so the copy may have none for these
requests. The model then does them, nothing undone or retired returns by itself, and what is learned again goes through
trials and the gate. The archives and restores are real; a scripted model plays the model."""
from contextlib import closing, contextmanager

import pytest

from neuroscifi.instance import checkpoints, learning_gate as gate, store
from neuroscifi.nervous import learn, record

from composekit import in_place
from nervous_typedkit import PAIRS, Person, renaming
from test_consolidate_skills import SAY, two, worked
from test_upgrade_recover import WHOLE, built, replaced  # noqa: F401 (a fixture)

RENAMES = [renaming(a, b) for a, b in PAIRS]


@pytest.fixture
def me(tmp_path):
    person = Person(tmp_path)
    yield person
    person.db.close()


@contextmanager
def restored(me, archive, tmp_path):
    """The individual that goes on from the copy."""
    checkpoints.restore(me.db, archive, tmp_path / "copy.sqlite", me.clock() + 100)
    copy = object.__new__(Person)
    copy.path, copy.ws, copy.grant, copy.clock = tmp_path / "copy.sqlite", me.ws, me.grant, me.clock
    copy.clock.advance(200)
    with closing(store.open_existing(copy.path)) as copy.db:
        yield copy


def archived(me, tmp_path):
    return checkpoints.create(me.db, me.path, tmp_path / "cps", me.clock())["id"]


def states(me):
    return {r["id"]: (r["state"], r["reason"]) for r in record.skills(me.db)}


def by_the_model(me, ask):
    out = me.ask(*ask)
    assert (out.outcome, out.fired) == ("verified", False)
    return out


def test_after_a_join_neither_of_the_two_is_in_use_in_the_copy(me, tmp_path):
    first, second = two(me)
    archive = archived(me, tmp_path)
    assert worked(me) == "consolidate"
    with restored(me, archive, tmp_path) as copy:
        assert states(copy) == {first["id"]: ("superseded", "superseded_by_version"),
                                second["id"]: ("retired", "consolidated")}
        assert record.reviews(copy.db, state="due") == [] and learn.due_reviews(copy.db, copy.clock()) == []
        by_the_model(copy, renaming("z1.txt", "y1.txt"))
        by_the_model(copy, renaming("z2.md", "y2.md", SAY))
        copy.sleep("cycle-8")
        back = {r["id"]: r for r in record.skills(copy.db, state="active")}
        assert back and not {first["id"], second["id"]} & set(back)
        for row in back.values():                                           # learned again: its own trials, and the gate
            assert sum(t["kind"] == "sandbox" and t["passed"] for t in record.trials(copy.db, row["id"])) >= 13
            assert row["reason"] == "validated"
        assert states(copy)[first["id"]][0] == "superseded" and states(copy)[second["id"]][0] == "retired"


def test_after_a_newer_version_the_old_one_is_not_in_use_in_the_copy(me, tmp_path):
    row = me.learn(RENAMES)
    archive = archived(me, tmp_path)
    replaced(me, row)
    with restored(me, archive, tmp_path) as copy:
        assert states(copy) == {row["id"]: ("superseded", "superseded_by_version")}
        by_the_model(copy, renaming("z1.txt", "y1.txt"))
        copy.sleep("cycle-8")
        assert states(copy)[row["id"]] == ("superseded", "superseded_by_version")      # nothing returned by itself
        assert all(r["reason"] == "validated" and r["id"] != row["id"] for r in record.skills(copy.db, state="active"))


@pytest.mark.parametrize("change", ["join", "version"])
def test_what_the_owner_undid_after_it_stays_undone_in_the_copy(me, tmp_path, change):
    row = two(me)[0] if change == "join" else me.learn(RENAMES)
    archive = archived(me, tmp_path)
    if change == "join":
        assert worked(me) == "consolidate"
    else:
        replaced(me, row)
    (now,) = record.skills(me.db, state="active")
    gate.undo(me.db, now["id"], me.clock())
    with restored(me, archive, tmp_path) as copy:
        by_the_model(copy, renaming("z1.txt", "y1.txt"))
        by_the_model(copy, renaming("z2.md", "y2.md", SAY))
        copy.sleep("cycle-8")
        assert record.skills(copy.db, state="active") == []
        by_the_model(copy, renaming("z3.txt", "y3.txt"))


def test_after_a_composite_moved_neither_it_nor_what_it_moved_from_is_in_use(built, tmp_path):  # noqa: F811
    me, parts, whole = built
    archive = archived(me, tmp_path)
    replaced(me, parts["rename"])
    learn.due_reviews(me.db, me.clock())
    (due,) = record.reviews(me.db, state="due")
    assert learn.review(me.db, due["id"], me.clock(), db_path=me.path, stop=lambda: False, guard=lambda db, n: None) == "upgrade"
    with restored(me, archive, tmp_path) as copy:
        assert states(copy)[whole["id"]][0] == states(copy)[parts["rename"]["id"]][0] == "superseded"
        assert [r["id"] for r in record.skills(copy.db, state="active")] == [parts["folder"]["id"]]
        by_the_model(copy, in_place(WHOLE))

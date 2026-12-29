"""What the owner's rollback and undo do to two skills that were joined into one (CONTINUAL, spec 8.2; L21, L25): a rollback
takes the joined version back and no more, so the other wording can be learned again; an undo of the one that was joined in
ends its wording alone. The skills, their lessons and their trials are real; a scripted model plays the model."""
import pytest

from nervous_typedkit import Person, renaming
from neuroscifi.instance import checkpoints, learning_gate as gate, store
from neuroscifi.instance.errors import NotFound
from neuroscifi.nervous import learn, record, skills
from test_consolidate_skills import SAY, due, free, in_use, says_first, says_other, two, worked


@pytest.fixture
def me(tmp_path):
    person = Person(tmp_path)
    yield person
    person.db.close()


def joined(me):
    """(the skill that stayed, as it was; the one joined into it; the joined version, in use)."""
    first, second = two(me)
    assert worked(me) == "consolidate"
    (kept,) = in_use(me)
    return first, second, kept


def stands(me, row):
    now = me.skill(row)
    return now["state"], now["reason"]


def lessons(row):
    return {*row["body"]["sources"], *row["body"]["held"]}


def refused(me, row):
    return record.refused_sources(me.db, skills._class_lineage(row))


def looked_at(me):
    """Every review that is due, worked."""
    due(me)
    return [learn.review(me.db, r["id"], me.clock(), db_path=me.path, stop=lambda: False, guard=free)
            for r in record.reviews(me.db, state="due")]


# ---- a rollback ----------------------------------------------------------------------------------------------------------

def test_rolling_back_a_joined_version_lets_the_other_wording_be_learned_again(me):
    first, second, kept = joined(me)
    assert skills.rollback(me.db, kept["id"], me.clock())["restored"] == first["id"]
    assert stands(me, kept) == ("rolled_back", "owner") and refused(me, first) == set()
    assert stands(me, second) == ("retired", "consolidated")                       # not put back in silence
    assert says_first(me, 1) and not says_other(me, 2)
    me.sleep("cycle-3")
    (again,) = [r for r in in_use(me) if r["id"] != first["id"]]
    assert (again["lineage"], again["reason"]) == (second["lineage"], "validated")
    assert sum(t["kind"] == "sandbox" and t["passed"] for t in record.trials(me.db, again["id"])) >= 13
    assert says_first(me, 3) and says_other(me, 4)


def test_what_the_owner_rolled_back_is_not_joined_again_by_itself(me):
    first, second, kept = joined(me)
    skills.rollback(me.db, kept["id"], me.clock())
    assert not says_other(me, 1)
    me.sleep("cycle-3")
    before = {r["id"] for r in in_use(me)}
    assert len(before) == 2 and looked_at(me) == [] and {r["id"] for r in in_use(me)} == before


def test_two_rollbacks_in_a_row_keep_the_other_wording_free_to_be_learned_too(me):
    """The later joined version had one more lesson in the other wording, which its own rollback refuses."""
    first, second, kept = joined(me)
    more = me.ask(*renaming("a9.ini", "b9.ini", SAY)).episode["id"]
    wider = skills.propose(me.db, dict(kept["body"], sources=[more, *kept["body"]["sources"]]), me.clock(), again=True,
                           lineage=kept["lineage"])
    record.move_skill(me.db, wider, "proposed", "eligible", "trials_passed", me.clock())
    skills.promote(me.db, wider, me.clock())
    assert skills.rollback(me.db, wider, me.clock())["restored"] == kept["id"] and refused(me, first) == {more}
    assert skills.rollback(me.db, kept["id"], me.clock())["restored"] == first["id"] and refused(me, first) == {more}
    me.sleep("cycle-3")
    assert says_first(me, 1) and says_other(me, 2)


@pytest.mark.parametrize("rolled_back_first", [False, True])
def test_an_undo_of_a_joined_version_keeps_refusing_what_it_brought(me, rolled_back_first):
    first, second, kept = joined(me)
    if rolled_back_first:
        skills.rollback(me.db, kept["id"], me.clock())
    gate.undo(me.db, kept["id"], me.clock())
    assert refused(me, first) == lessons(second)
    for n in range(3):
        assert not says_other(me, n)
    me.sleep("cycle-3")
    assert [r["id"] for r in in_use(me)] == ([first["id"]] if rolled_back_first else []) and not says_other(me, 4)

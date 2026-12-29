"""The owner's undo of a skill in any state (CONTINUAL L25), what a forget may put back, and the routes of a skill that
leaves use by a demotion or a newer version: its steps are taken back once. The skills, their lessons, the archives and the
restores are real; a scripted model plays the model."""
import pytest

from nervous_typedkit import PAIRS, Person, renaming
from neuroscifi.cli import main
from neuroscifi.instance import checkpoints, governance, learning_gate as gate, store
from neuroscifi.instance.errors import NotFound
from neuroscifi.nervous import learn, record, skills, trials

RENAMES = [renaming(a, b) for a, b in PAIRS]
CASES = ("proposed", "eligible", "active", "quarantined", "superseded", "rolled_back", "retired")


@pytest.fixture
def me(tmp_path):
    person = Person(tmp_path)
    yield person
    person.db.close()


def fires(me, n):
    return me.ask(*renaming(f"z{n}.txt", f"y{n}.txt")).fired


def moves(me):
    return {r[:2]: r[2] for r in me.db.execute("SELECT env_class, verb, n FROM nervous_routes ORDER BY 1, 2")}


def set_aside(me, row, monkeypatch):
    record.add_review(me.db, row["id"], "inactive", me.clock())
    (due,) = record.reviews(me.db, state="due")
    with monkeypatch.context() as m:
        m.setattr(trials, "_run", lambda *a: (False, 1, {"post": 0}))
        assert learn.review(me.db, due["id"], me.clock(), db_path=me.path, stop=lambda: False,
                            guard=lambda db, n: None) == "quarantine"


def another(me, row, **changed):
    """A version with another body, eligible."""
    made = skills.propose(me.db, dict(row["body"], **(changed or {"pre": []})), me.clock(), lineage=row["lineage"])
    record.move_skill(me.db, made, "proposed", "eligible", "trials_passed", me.clock())
    return made


def undone(db, row):
    return gate.tier(db, gate.skill_change(db, row)).reason == "undone"


def refusable(me, row):
    """The refusal of the contract itself, under a lineage nobody refused."""
    return undone(me.db, dict(row, lineage="f" * 16, state="eligible"))


def in_state(me, state, monkeypatch):
    row = me.learn(RENAMES)
    if state == "quarantined":
        set_aside(me, row, monkeypatch)
    elif state in ("proposed", "eligible"):
        made = skills.propose(me.db, dict(row["body"], pre=[]), me.clock())
        if state == "eligible":
            record.move_skill(me.db, made, "proposed", "eligible", "trials_passed", me.clock())
        row = {"id": made}
    elif state == "superseded":
        skills.promote(me.db, another(me, row), me.clock())
    elif state == "rolled_back":
        for _ in range(skills.DEMOTE_STREAK):
            skills.record_use(me.db, row["id"], None, me.clock())
    elif state == "retired":
        record.move_skill(me.db, row["id"], "active", "retired", "obsolete", me.clock())
    row = me.skill(row)
    assert row["state"] == state
    return row


@pytest.mark.parametrize("state", CASES)
def test_the_owners_undo_works_in_every_state_and_is_for_good(me, monkeypatch, state):
    row = in_state(me, state, monkeypatch)
    me.clock.advance(60)
    try:
        said = gate.undo(me.db, row["id"], me.clock())
    except NotFound:
        said = None
    assert said == {"undone": row["id"], "kind": "skill"}
    assert me.skill(row)["state"] in ("rolled_back", "retired", "superseded")
    assert refusable(me, row) and record.reviews(me.db, state="due") == []
    with pytest.raises(NotFound):
        gate.undo(me.db, row["id"], me.clock())
    assert skills.propose(me.db, row["body"], me.clock()) is None


def test_an_undone_quarantined_skill_closes_its_review_and_stays_undone_in_a_restored_copy(me, tmp_path, monkeypatch):
    row = me.learn(RENAMES)
    in_use = checkpoints.create(me.db, me.path, tmp_path / "cps", me.clock())["id"]
    set_aside(me, row, monkeypatch)
    aside = checkpoints.create(me.db, me.path, tmp_path / "cps", me.clock())["id"]
    routes = moves(me)
    try:
        gate.undo(me.db, row["id"], me.clock())
    except NotFound:
        pass
    now = me.skill(row)
    assert (now["state"], now["reason"]) == ("retired", "owner") and moves(me) == routes
    assert [(r["state"], r["decision"]) for r in record.reviews(me.db)] == [("done", "quarantine"), ("done", "retire")]
    for n, archive in enumerate((in_use, aside)):
        checkpoints.restore(me.db, archive, tmp_path / f"copy{n}.sqlite", me.clock() + 100)
        copy = store.open_existing(tmp_path / f"copy{n}.sqlite")
        try:
            assert record.skills(copy, state=("active", "quarantined")) == [] and record.reviews(copy, state="due") == []
            assert undone(copy, record.skill(copy, row["id"])) and skills.propose(copy, row["body"], me.clock()) is None
            alias = skills.propose(copy, dict(row["body"], steps=[dict(row["body"]["steps"][0], expect=[])]), me.clock(),
                                   lineage="e" * 16)
            assert undone(copy, record.skill(copy, alias))
        finally:
            copy.close()


def test_undoing_an_earlier_version_leaves_the_later_one_and_the_owners_rollback_does_not_bring_it_back(me):
    first = me.learn(RENAMES)
    second = another(me, first, post=first["body"]["post"][:1])
    skills.promote(me.db, second, me.clock())
    try:
        gate.undo(me.db, first["id"], me.clock())
    except NotFound:
        pass
    later = record.skill(me.db, second)
    assert refusable(me, me.skill(first)) and later["state"] == "active" and not undone(me.db, later)
    assert skills.rollback(me.db, second, me.clock())["restored"] is None
    assert record.skills(me.db, state="active") == []


# ---- what a forget puts back ---------------------------------------------------------------------------------------------

def two_versions(me, owner=False):
    """(the first version, superseded; the task that taught only the second one). `owner`: the first is the owner's."""
    first = me.learn(RENAMES)
    if owner:
        with store.write(me.db):
            ledger = record.add_ledger(me.db, change=skills.change_words(first), evidence={}, decision="retain",
                                       decided_by="owner", now=me.clock())
            me.db.execute("UPDATE nervous_skills SET ledger_id=? WHERE id=?", (ledger, first["id"]))
    taught = me.ask(*renaming("a1.md", "b1.md"))
    me.sleep("cycle-2")
    (second,) = record.skills(me.db, state="active")
    assert second["version"] == 2 and me.skill(first)["state"] == "superseded"
    return first, taught.task


@pytest.mark.parametrize("passes", ["on record", "none", "none, the owner's"])
def test_a_forget_puts_back_only_a_version_with_the_support_a_demotion_asks_for(me, passes):
    first, taught = two_versions(me, owner=passes.endswith("owner's"))
    with store.write(me.db):
        if passes != "on record":
            me.db.execute("DELETE FROM nervous_trials WHERE skill_id=? AND kind='sandbox'", (first["id"],))
    governance.forget_research(me.db, taught, me.clock())
    if passes == "none":
        assert me.skill(first)["state"] == "superseded" and record.skills(me.db, state="active") == []
        assert not fires(me, 1)
    else:
        assert me.skill(first)["state"] == "active" and fires(me, 1)


# ---- the routes ------------------------------------------------------------------------------------------------------------

def test_a_version_that_is_replaced_and_comes_back_has_each_step_taken_back_once(me):
    first = me.learn(RENAMES)
    learned = moves(me)
    assert fires(me, 1) and fires(me, 2) and moves(me) != learned
    me.clock.advance(60)
    second = another(me, first)
    skills.promote(me.db, second, me.clock())
    assert moves(me) == learned                                    # replaced: what it did is taken back
    assert fires(me, 3)
    me.clock.advance(60)
    assert skills.rollback(me.db, second, me.clock())["restored"] == first["id"]
    assert moves(me) == learned
    me.clock.advance(60)
    assert fires(me, 4)
    me.clock.advance(60)
    gate.undo(me.db, first["id"], me.clock())
    assert moves(me) == learned                                    # and the steps before it was replaced are not again


def test_a_live_demotion_takes_back_the_steps_of_the_skill(me):
    row = me.learn(RENAMES)
    learned = moves(me)
    assert fires(me, 1) and moves(me) != learned
    for _ in range(skills.DEMOTE_STREAK):
        me.clock.advance(60)
        skills.record_use(me.db, row["id"], None, me.clock())
    assert me.skill(row)["state"] == "rolled_back" and moves(me) == learned


def forget(me, episode_id):
    governance.forget_research(me.db, record.episode(me.db, episode_id)["task_id"], me.clock())


def test_forgetting_a_lesson_takes_back_the_steps_of_the_skill_it_ends_once(me):
    first, taught = two_versions(me)
    learned = moves(me)
    assert fires(me, 1) and fires(me, 2) and moves(me) != learned
    me.clock.advance(60)
    governance.forget_research(me.db, taught, me.clock())            # the first version is back in use
    assert me.skill(first)["state"] == "active" and moves(me) == learned
    me.clock.advance(60)
    assert fires(me, 3) and moves(me) != learned
    me.clock.advance(60)
    forget(me, first["body"]["sources"][0])
    assert record.skills(me.db, state="active") == [] and moves(me) == learned


def test_forgetting_a_task_no_skill_in_use_learned_from_leaves_the_routes(me):
    me.learn(RENAMES)
    other = me.ask(*renaming("late.txt", "later.txt", "Please rename the file {} to {}"))
    assert fires(me, 1)
    before = moves(me)
    governance.forget_research(me.db, other.task, me.clock())
    assert moves(me) == before and fires(me, 2)


def test_a_restore_that_replays_the_forget_takes_the_steps_back_in_the_copy_too(me, tmp_path):
    row = me.learn(RENAMES)
    learned = moves(me)
    assert fires(me, 1)
    me.clock.advance(60)
    archive = checkpoints.create(me.db, me.path, tmp_path / "cps", me.clock())["id"]
    forget(me, row["body"]["sources"][0])
    checkpoints.restore(me.db, archive, tmp_path / "copy.sqlite", me.clock() + 100)
    copy = store.open_existing(tmp_path / "copy.sqlite")
    try:
        assert record.skills(copy, state="active") == []
        assert {r[:2]: r[2] for r in copy.execute("SELECT env_class, verb, n FROM nervous_routes")} == learned
    finally:
        copy.close()


# ---- an undo of what waits, when something else already refuses it -----------------------------------------------------------

@pytest.mark.parametrize("state", ["proposed", "eligible", "quarantined"])
def test_a_waiting_twin_of_an_undone_skill_is_taken_back_itself(me, state):
    row = me.learn(RENAMES)
    twin = skills.propose(me.db, row["body"], me.clock(), lineage="e" * 16)
    for old, new, why in (("proposed", "eligible", "trials_passed"), ("eligible", "active", "validated"),
                          ("active", "quarantined", "review"))[:{"proposed": 0, "eligible": 1, "quarantined": 3}[state]]:
        record.move_skill(me.db, twin, old, new, why, me.clock())
    gate.undo(me.db, row["id"], me.clock())
    assert undone(me.db, record.skill(me.db, twin))                                # (the same procedure)
    assert gate.undo(me.db, twin, me.clock())["undone"] == twin
    now = record.skill(me.db, twin)
    assert (now["state"], now["reason"]) == ("retired", "owner") and [f"skill.{'e' * 16}", 0] in record._refusals(me.db)
    with pytest.raises(NotFound):
        gate.undo(me.db, twin, me.clock())


def test_an_undo_says_that_another_skill_that_does_the_same_stays_in_use(me, capsys):
    row = me.learn(RENAMES)
    twin = skills.propose(me.db, row["body"], me.clock(), lineage="e" * 16)
    record.move_skill(me.db, twin, "proposed", "eligible", "trials_passed", me.clock())
    record.move_skill(me.db, twin, "eligible", "active", "validated", me.clock())
    assert main(["learned", "undo", row["id"], "--db", str(me.path)]) == 0
    assert capsys.readouterr().out.splitlines()[1:] == [gate.STILL]
    assert record.skill(me.db, twin)["state"] == "active"
    assert gate.undo(me.db, twin, me.clock()) == {"undone": twin, "kind": "skill"}

"""A new version takes over from the one in use only after it did what that one must still do (CONTINUAL, spec 8.2); what is
built on a replaced skill moves to the new version by trials of its own; a skill whose parts are gone is retired as obsolete;
and only a body a review retired comes back, by trials and the gate. The skills, their lessons and their trials are real; a
scripted model plays the model."""
import pytest

from composekit import in_place
from nervous_typedkit import FOLDERS, PAIRS, Person, absent, exists, folder, make, move, renaming, there
from neuroscifi.instance import learning_gate as gate
from neuroscifi.nervous import learn, record, skills, trials

RENAMES = [renaming(a, b) for a, b in PAIRS]


class Killed(BaseException):
    """The process died here."""


@pytest.fixture
def me(tmp_path):
    person = Person(tmp_path)
    yield person
    person.db.close()


def free(_db, _operations):
    """A guard that lets everything through."""


def stands(me, row):
    now = record.skill(me.db, row if isinstance(row, str) else row["id"])
    return now["state"], now["reason"]


def in_use(me, lineage=None):
    return [r["id"] for r in record.skills(me.db, state="active", lineage=lineage)]


def tried(me, row, **changed):
    """Another version of a skill, through its own trials."""
    made = skills.propose(me.db, dict(row["body"], **changed), me.clock(), lineage=row["lineage"])
    assert trials.evaluate(me.db, made, me.clock(), db_path=me.path)["state"] == "eligible", record.trials(me.db, made)
    return made


def gated(me, skill_id):
    return learn.promote(me.db, skill_id, me.clock(), free)


def subjects(me, skill_id):
    return {t["subject"] for t in record.trials(me.db, skill_id) if t["kind"] == "regression" and t["passed"]}


# ---- a new version -----------------------------------------------------------------------------------------------------

def into_folder(name):
    """One request of two things: a folder, and a file moved into it."""
    return (f"Create a folder named d{name} and move {name}.txt to d{name}/{name}.txt", [f"{name}.txt"],
            [there(f"d{name}"), exists(f"d{name}/{name}.txt"), absent(f"{name}.txt")],
            [make(f"d{name}"), move(f"{name}.txt", f"d{name}/{name}.txt")])


def test_a_version_that_does_the_old_ones_cases_takes_over(me):
    row = me.learn(RENAMES)
    better = tried(me, row, pre=[])
    assert gated(me, better) == ("promote", "validated")
    assert in_use(me) == [better] and stands(me, row) == ("superseded", "superseded_by_version")
    assert set(row["body"]["sources"]) <= subjects(me, better)
    assert me.ask(*renaming("z1.txt", "y1.txt")).fired


def test_a_faster_version_that_leaves_a_part_out_is_refused(me):
    row = me.learn([into_folder(n) for n in "abc"])
    assert len(row["body"]["steps"]) == 2
    faster = tried(me, row, steps=row["body"]["steps"][:1], post=row["body"]["post"][:1])    # its own checks all pass
    assert gated(me, faster) == ("rejected", "regression_failed")
    assert stands(me, faster) == ("retired", "regression_failed") and in_use(me) == [row["id"]]
    assert gated(me, faster) == ("rejected", "regression_failed")
    assert skills.propose(me.db, record.skill(me.db, faster)["body"], me.clock()) is None


def test_a_version_is_held_to_the_old_ones_checks_and_not_only_its_own(me, monkeypatch):
    row = me.learn([into_folder(n) for n in "abc"])
    faster = tried(me, row, steps=row["body"]["steps"][:1], post=row["body"]["post"][:1])
    monkeypatch.setattr(trials, "takes", lambda *a: True)
    assert gated(me, faster) == ("rejected", "regression_failed") and in_use(me) == [row["id"]]
    failed = [t for t in record.trials(me.db, faster) if t["kind"] == "regression"]
    assert failed and not failed[-1]["passed"]


def test_a_version_that_no_longer_takes_a_request_the_old_one_took_is_refused(me):
    row = me.learn([*RENAMES[:2], renaming("todo.md", "done.md")])
    lessons = {e: record.episode(me.db, e) for e in row["body"]["sources"]}
    texts = [e for e in lessons if ".txt" in me.db.execute(
        "SELECT objective FROM web_tasks WHERE id=?", (lessons[e]["task_id"],)).fetchone()[0]]
    assert 0 < len(texts) < len(lessons)
    narrower = tried(me, row, pre=[], sources=texts, held=[])
    assert gated(me, narrower) == ("rejected", "regression_failed") and in_use(me) == [row["id"]]


def test_a_version_is_compared_with_the_first_one_too(me):
    row = me.learn(RENAMES)
    second = tried(me, row, pre=[])
    assert gated(me, second)[0] == "promote"
    third = tried(me, row, pre=[], post=row["body"]["post"][::-1])
    assert gated(me, third)[0] == "promote"
    assert len([t for t in record.trials(me.db, third) if t["kind"] == "regression" and t["passed"]]) >= 6


def test_a_kill_while_a_version_takes_over_leaves_the_old_one(me, monkeypatch):
    row = me.learn(RENAMES)
    better, real = tried(me, row, pre=[]), record.move_skill

    def dies(db, skill_id, old, new, *a, **kw):
        real(db, skill_id, old, new, *a, **kw)
        if new == "active":
            raise Killed()
    with monkeypatch.context() as m:
        m.setattr(record, "move_skill", dies)
        with pytest.raises(Killed):
            gated(me, better)
    assert in_use(me) == [row["id"]] and stands(me, better)[0] == "eligible"
    counted = len(record.trials(me.db, better))
    assert gated(me, better)[0] == "promote" and in_use(me) == [better]
    assert len(record.trials(me.db, better)) == counted >= 19           # what it showed is kept, and not tried again


# ---- what is built on a skill --------------------------------------------------------------------------------------------

WHOLE = ("Create a folder named trips and move a.txt to trips/a.txt", ["a.txt"],
         [there("trips"), exists("trips/a.txt"), absent("a.txt")], [make("trips"), move("a.txt", "trips/a.txt")])


@pytest.fixture
def built(me):
    """(the individual, {"folder", "rename"}: the parts, the composite in use)."""
    parts = {}
    for name, asks in (("folder", [folder(n) for n in FOLDERS]), ("rename", RENAMES)):
        assert [me.ask(*in_place(a)).outcome for a in asks] == ["verified"] * 3
        me.sleep("cycle-" + name)
        (parts[name],) = [r for r in record.skills(me.db, state="active") if r["id"] not in {
            p["id"] for p in parts.values()}]
    asked = me.ask(*in_place(WHOLE))
    assert (asked.outcome, asked.fired) == ("verified", False)
    whole, word = learn.combine(me.db, [asked.episode["id"]], me.clock(), free)
    assert word == "induced"
    assert trials.evaluate(me.db, whole, me.clock(), db_path=me.path)["state"] == "eligible"
    assert gated(me, whole)[0] == "promote"
    return me, parts, record.skill(me.db, whole)


def replaced(me, part):
    newer = tried(me, part, pre=[])
    assert gated(me, newer)[0] == "promote"
    return newer


def worked(me):
    """The one due review worked: its word, None when none is due."""
    learn.due_reviews(me.db, me.clock())
    due = record.reviews(me.db, state="due")
    assert len(due) <= 1
    return learn.review(me.db, due[0]["id"], me.clock(), db_path=me.path, stop=lambda: False, guard=free) if due else None


def pins(row):
    return {pin["lineage"]: pin["skill"] for pin in row["body"]["uses"]}


def test_a_composite_stands_on_the_old_version_until_its_own_trials_pass(built):
    me, parts, whole = built
    newer = replaced(me, parts["rename"])
    assert stands(me, whole)[0] == "active" and pins(whole)[parts["rename"]["lineage"]] == parts["rename"]["id"]
    assert worked(me) == "upgrade"
    (now,) = in_use(me, whole["lineage"])
    moved = record.skill(me.db, now)
    assert moved["version"] == 2 and pins(moved) == {parts["folder"]["lineage"]: parts["folder"]["id"],
                                                     parts["rename"]["lineage"]: newer}
    assert stands(me, whole) == ("superseded", "superseded_by_version")
    ran = record.trials(me.db, now)
    assert sum(t["kind"] == "sandbox" and t["passed"] for t in ran) >= 16 and subjects(me, now)
    assert worked(me) is None


def test_a_composite_whose_trials_fail_stays_on_the_old_version(built, monkeypatch):
    me, parts, whole = built
    newer, real = replaced(me, parts["rename"]), trials._run
    monkeypatch.setattr(trials, "_run", lambda body, *a: (False, 1, {"post": 0}) if any(
        pin["skill"] == newer for pin in body["uses"]) else real(body, *a))
    assert worked(me) == "keep"
    assert in_use(me, whole["lineage"]) == [whole["id"]] and stands(me, whole)[0] == "active"
    assert [r["reason"] for r in record.skills(me.db, lineage=whole["lineage"], state="retired")] == ["trial_failed"]
    assert worked(me) is None                                       # and it is not tried again for the same version


def test_a_kill_while_a_composite_moves_leaves_it_on_the_old_version(built, monkeypatch):
    me, parts, whole = built
    replaced(me, parts["rename"])
    with monkeypatch.context() as m:
        m.setattr(record, "decide_review", lambda *a, **kw: (_ for _ in ()).throw(Killed()))
        try:
            ended = worked(me)
        except Killed:
            ended = "killed"
    assert ended == "killed" and in_use(me, whole["lineage"]) == [whole["id"]]
    assert worked(me) == "upgrade" and len(record.skills(me.db, lineage=whole["lineage"])) == 2


def test_a_composite_whose_part_was_retired_is_retired_as_obsolete(built):
    me, parts, whole = built
    record.move_skill(me.db, parts["rename"]["id"], "active", "quarantined", "review", me.clock())
    learn.due_reviews(me.db, me.clock())
    record.move_skill(me.db, parts["rename"]["id"], "quarantined", "retired", "review", me.clock())
    assert worked(me) == "retire" and stands(me, whole) == ("retired", "obsolete")
    assert me.db.execute("SELECT decision, decided_by FROM improvement_ledger ORDER BY id DESC LIMIT 1").fetchone() == (
        "revert", "gate")


def test_a_composite_whose_part_the_owner_took_back_is_not_called_obsolete(built):
    me, parts, whole = built
    skills.retire(me.db, parts["rename"]["id"], me.clock())
    assert stands(me, whole) == ("quarantined", "dependency")                      # at once, with its part
    assert worked(me) == "retire" and stands(me, whole) == ("retired", "review")


# ---- coming back ---------------------------------------------------------------------------------------------------------

def ended(me, row, how):
    """The skill in use leaves it as `how` says."""
    if how == "review":
        record.move_skill(me.db, row["id"], "active", "quarantined", "review", me.clock())
        record.move_skill(me.db, row["id"], "quarantined", "retired", "review", me.clock())
    elif how in ("consolidated", "obsolete", "decayed"):
        record.move_skill(me.db, row["id"], "active", "retired", how, me.clock())
    elif how == "live_failure":
        skills.demote(me.db, row["id"], me.clock(), reason="live_failure")
    elif how == "owner":
        skills.retire(me.db, row["id"], me.clock())
    else:
        gate.undo(me.db, row["id"], me.clock())


def again(me, row):
    return learn.build(me.db, "files", row["intent_class"], row["env_class"], me.clock(), free)


@pytest.mark.parametrize("how", ["consolidated", "obsolete", "review"])
def test_a_body_a_review_retired_comes_back_by_trials_and_the_gate_only(me, how):
    row = me.learn(RENAMES)
    ended(me, row, how)
    back, word = again(me, row)
    assert word == "induced" and stands(me, back) == ("proposed", "recovered") and in_use(me) == []
    assert record.skill(me.db, back)["version"] == 2 and record.trials(me.db, back) == []
    assert gated(me, back)[0] == "rejected" and in_use(me) == []
    assert trials.evaluate(me.db, back, me.clock(), db_path=me.path)["state"] == "eligible" and in_use(me) == []
    assert gated(me, back)[0] == "promote" and in_use(me) == [back]


@pytest.mark.parametrize("how", ["decayed", "live_failure", "owner", "undo"])
def test_nothing_else_comes_back(me, how):
    row = me.learn(RENAMES)
    ended(me, row, how)
    assert again(me, row)[0] is None and skills.propose(me.db, row["body"], me.clock()) is None
    assert len(record.skills(me.db)) == 1


def test_a_body_a_review_retired_and_the_owner_then_took_back_stays_away(me):
    row = me.learn(RENAMES)
    ended(me, row, "consolidated")
    gate.undo(me.db, row["id"], me.clock())
    assert again(me, row)[0] is None and skills.propose(me.db, row["body"], me.clock()) is None

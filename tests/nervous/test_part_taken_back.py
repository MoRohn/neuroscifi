"""What a skill built from others does when one of its parts leaves use: it leaves use with the part, in the same
transaction, with its routes, and says so; it comes back with a part that was only set aside, and never with one the owner
took back, not even when the owner allows that part again or restores an old archive."""
from contextlib import closing

import pytest

import composekit as kit
from composekit import trip
from neuroscifi.instance import checkpoints, governance, learning_gate as gate, store
from neuroscifi.instance.errors import Conflict
from neuroscifi.nervous import compose, learn, record, skills

DAY = 86400.0
ASIDE = ("quarantined", "dependency")


@pytest.fixture(scope="module")
def learned(tmp_path_factory):
    return kit.teach(tmp_path_factory.mktemp("taught"))


@pytest.fixture
def me(learned, tmp_path):
    asked = kit.Asked(learned, tmp_path)
    yield asked
    asked.db.close()


def stands(me, row):
    now = me.row(row["id"])
    return now["state"], now["reason"]


def due(me):
    return {d["skill"]: d["review"] for d in learn.due_reviews(me.db, me.clock())}


def review(me, row):
    return learn.review(me.db, due(me)[row["id"]], me.clock(), db_path=me.path, stop=lambda: False,
                        guard=lambda _db, _operations: None)


def routes(me):
    return {tuple(r[:2]): r[2] for r in me.db.execute("SELECT env_class, verb, n FROM nervous_routes ORDER BY 1, 2")}


def used(me):
    out = me.ask(*trip())
    assert out.outcome == "verified"
    return out.episode["skill_id"]


def built_on(me, row):
    """A skill in use that is built from `row`, itself a composite: none is made today, and one that is there is followed."""
    pin = {**row["body"]["uses"][0], "skill": row["id"], "lineage": row["lineage"], "version": row["version"],
           "digest": row["body_digest"]}
    body = dict(row["body"], uses=[pin, row["body"]["uses"][1]])
    made = record.add_skill(me.db, {
        "lineage": "f" * 16, "version": 1, "environment": "files", "env_class": row["env_class"],
        "intent_class": row["intent_class"], "verbs": row["verbs"], "body": body, "body_digest": skills.digest_of(body),
        "support": 2, "origin_device": "home"}, body["sources"], me.clock())
    record.move_skill(me.db, made, "proposed", "eligible", "trials_passed", me.clock())
    record.move_skill(me.db, made, "eligible", "active", "owner", me.clock())
    return me.row(made)


def allowed_again(me, name):
    part = me.row(name)
    with store.write(me.db):
        skills._allow(me.db, part)                                                 # (as the owner's promotion does)
    assert not gate.undone(me.db, gate.skill_change(me.db, part))


def in_use_again(me, name):
    """The owner allows a part that was taken back, and its very row is in use again (no command does this today)."""
    allowed_again(me, name)
    me.sql("DROP TRIGGER nervous_skills_moves")
    me.sql("UPDATE nervous_skills SET state='active', reason='owner' WHERE id=?", me.named[name])


# ---- the owner's undo ----------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("name", ["folder", "rename"])
def test_the_undo_of_a_part_takes_the_composite_out_of_use_with_it(me, name):
    whole = me.in_use()
    assert used(me) == whole["id"]
    before = routes(me)
    gate.undo(me.db, me.named[name], me.clock())
    assert stands(me, whole) == ASIDE and compose.lost(me.db, next(
        p for p in whole["body"]["uses"] if p["skill"] == me.named[name])) == "undone"
    assert sum(routes(me).values()) < sum(before.values())
    assert whole["id"] not in {i["id"] for i in gate.listing(me.db, now=me.clock())["items"]}
    assert me.db.execute("SELECT decision, decided_by FROM improvement_ledger WHERE id=?",
                         (me.row(whole["id"])["ledger_id"],)).fetchone()[:] == ("revert", "gate")


def test_the_undo_and_what_it_takes_along_are_one_transaction(me, monkeypatch):
    whole = me.in_use()
    monkeypatch.setattr(record, "add_review", lambda *a, **kw: 1 / 0)
    with pytest.raises(ZeroDivisionError):
        gate.undo(me.db, me.named["rename"], me.clock())
    assert stands(me, whole)[0] == me.row("rename")["state"] == "active" and record._refusals(me.db) == []


def test_a_composite_of_a_composite_goes_with_the_part_of_its_part(me):
    whole = me.in_use()
    outer = built_on(me, whole)
    gate.undo(me.db, me.named["rename"], me.clock())
    assert stands(me, whole) == stands(me, outer) == ASIDE
    assert skills._part_taken(me.db, me.row(whole["id"])) and skills._part_taken(me.db, me.row(outer["id"]))


def test_the_undo_of_another_skill_leaves_the_composite_alone(me):
    whole = me.in_use()
    gate.undo(me.db, me.named["remove"], me.clock())
    assert stands(me, whole)[0] == "active" and not skills._part_taken(me.db, me.row(whole["id"]))


def test_the_undo_of_the_replaced_version_a_composite_is_built_on_takes_it_along(me):
    whole, part = me.in_use(), me.row("rename")
    newer = skills.propose(me.db, dict(part["body"], pre=[]), me.clock(), lineage=part["lineage"])
    record.move_skill(me.db, newer, "proposed", "eligible", "trials_passed", me.clock())
    skills.promote(me.db, newer, me.clock())
    assert me.row("rename")["state"] == "superseded" and stands(me, whole)[0] == "active"
    gate.undo(me.db, me.named["rename"], me.clock())
    assert stands(me, whole) == ASIDE


@pytest.mark.parametrize("was", ["in use", "waiting", "set aside"])
def test_allowing_the_part_again_does_not_bring_the_composite_back(me, was):
    whole = me.tried()[1] if was == "waiting" else me.in_use()
    if was == "set aside":
        skills.demote(me.db, me.named["folder"], me.clock(), reason="live_failure")
        assert stands(me, whole) == ASIDE
    gate.undo(me.db, me.named["rename"], me.clock())
    in_use_again(me, "rename")
    if was == "set aside":
        me.sql("UPDATE nervous_skills SET state='active', reason='revalidated' WHERE id=?", me.named["folder"])
    assert compose.standing(me.db, whole["body"], ("active",)) == ""               # its parts are all there
    me.clock.advance(2 * DAY)
    if was == "waiting":
        assert skills.promote_validated(me.db, me.clock(), cfg=kit.CFG) == []
        assert skills._unsupported(me.db, me.row(whole["id"]), kit.CFG).startswith("component_inactive: ")
        skills.promote(me.db, whole["id"], me.clock(), cfg=kit.CFG)                # the owner's own act does
        assert stands(me, whole)[0] == "active" and not skills._unfit(me.db, me.row(whole["id"]))
        return
    assert review(me, whole) == "retire" and stands(me, whole) == ("retired", "review")
    assert used(me) != whole["id"]


# ---- the other ways a part leaves use ------------------------------------------------------------------------------------

def test_a_part_the_owner_retires_takes_the_composite_along(me):
    whole = me.in_use()
    skills.retire(me.db, me.named["folder"], me.clock())
    assert stands(me, whole) == ASIDE and skills._part_taken(me.db, me.row(whole["id"]))
    me.clock.advance(2 * DAY)
    assert review(me, whole) == "retire" and stands(me, whole) == ("retired", "review")


def failing_part(me, monkeypatch, name="rename"):
    """A part that fails its review is set aside."""
    record.add_review(me.db, me.named[name], "inactive", me.clock())
    with monkeypatch.context() as m:
        m.setattr("neuroscifi.nervous.trials._run", lambda *a: (False, 1, {"post": 0}))
        assert review(me, me.row(name)) == "quarantine"


def test_a_composite_follows_a_part_that_is_set_aside_and_comes_back_with_it(me, monkeypatch):
    whole = me.in_use()
    failing_part(me, monkeypatch)
    assert stands(me, whole) == ASIDE and not skills._part_taken(me.db, me.row(whole["id"]))
    me.clock.advance(2 * DAY)
    assert whole["id"] not in due(me)                                              # it waits for its part
    held = record.reviews(me.db, skill_id=whole["id"], state="due")[0]["id"]
    assert learn.review(me.db, held, me.clock(), db_path=me.path, stop=lambda: False,
                        guard=lambda _db, _operations: None) == "stopped" and stands(me, whole) == ASIDE
    assert review(me, me.row("rename")) == "retest" and me.row("rename")["state"] == "active"
    assert stands(me, whole) == ASIDE
    assert review(me, whole) == "retest" and stands(me, whole) == ("active", "revalidated")
    assert used(me) == whole["id"]


def test_a_composite_ends_with_a_part_that_was_set_aside_and_did_not_come_back(me, monkeypatch):
    whole = me.in_use()
    failing_part(me, monkeypatch)
    me.clock.advance(2 * DAY)
    with monkeypatch.context() as m:
        m.setattr("neuroscifi.nervous.trials._run", lambda *a: (False, 1, {"post": 0}))
        assert review(me, me.row("rename")) == "retire"
    assert review(me, whole) == "retire" and stands(me, whole) == ("retired", "review")


def test_a_forgotten_lesson_of_a_part_takes_the_composite_out_of_use(me):
    whole = me.in_use()
    lesson = me.row("folder")["body"]["sources"][0]
    governance.forget_research(me.db, record.episode(me.db, lesson)["task_id"], me.clock())
    assert stands(me, whole) == ("retired", "source_forgotten") and me.row(whole["id"])["body"] is None
    assert used(me) != whole["id"]


# ---- a return to use, while a part leaves ----------------------------------------------------------------------------------

def set_aside(me, word):
    """A composite whose review stopped it, a day later: it is due to be tried again, and all its parts are in use."""
    whole = me.in_use()
    with store.write(me.db):
        record.move_skill(me.db, whole["id"], "active", "quarantined", word, me.clock())
        record.add_review(me.db, whole["id"], "inactive", me.clock())
    me.clock.advance(2 * DAY)
    return whole


def leaves(me, how, name="rename"):
    if how == "undone":
        gate.undo(me.db, me.named[name], me.clock())
    else:
        failed = me.row(name)
        with store.write(me.db):
            record.move_skill(me.db, failed["id"], "active", "quarantined", "review", me.clock())
            record.add_review(me.db, failed["id"], "inactive", me.clock())
            skills.set_aside_built_on(me.db, me.clock())


def when(monkeypatch, moment, act):
    """`act` happens once: at the first trial of a review, at its last question to the gate, or as it is written down."""
    where, name = {"at a trial": (learn.trials, "_run"), "at the gate": (skills, "_unsupported"),
                   "at the decision": (learn, "_decided")}[moment]
    real, done = getattr(where, name), []

    def then(*a, **kw):
        if not done:
            done.append(1)
            act()
        return real(*a, **kw)
    monkeypatch.setattr(where, name, then)
    return done


@pytest.mark.parametrize("moment", ["at a trial", "at the gate", "at the decision"])
@pytest.mark.parametrize("how", ["undone", "set aside"])
def test_a_composite_tried_again_does_not_return_when_a_part_leaves_meanwhile(me, monkeypatch, how, moment):
    whole = set_aside(me, "dependency")
    with monkeypatch.context() as m:
        done = when(m, moment, lambda: leaves(me, how))
        word = review(me, whole)
    assert done and word != "retest" and stands(me, whole) == ASIDE
    assert whole["id"] not in {i["id"] for i in gate.listing(me.db, now=me.clock())["items"]}
    assert skills._part_taken(me.db, me.row(whole["id"])) == (how == "undone")
    assert whole["id"] not in due(me)                                              # it waits for the part
    if how == "set aside":
        me.clock.advance(2 * DAY)
        assert review(me, me.row("rename")) == "retest"
        assert review(me, whole) == "retest" and stands(me, whole) == ("active", "revalidated")
        assert used(me) == whole["id"]


def test_what_a_composite_was_set_aside_for_gives_way_to_the_part_it_lacks_now(me, monkeypatch):
    whole = set_aside(me, "review")
    when(monkeypatch, "at the decision", lambda: leaves(me, "undone"))
    assert review(me, whole) == "quarantine" and stands(me, whole) == ASIDE
    assert record.reviews(me.db, skill_id=whole["id"], state="due")[0]["trigger_word"] == "dependency_changed"


def two_versions(me):
    """A composite whose second version, one check stricter, is in use: (the first, the second)."""
    first = me.in_use()
    made = record.add_skill(me.db, {
        **{k: first[k] for k in ("lineage", "environment", "env_class", "intent_class", "verbs", "body", "support",
                                 "origin_device")}, "version": 2, "body_digest": "e" * 64}, first["body"]["sources"], me.clock())
    with store.write(me.db):
        record.move_skill(me.db, made, "proposed", "eligible", "trials_passed", me.clock())
        record.move_skill(me.db, first["id"], "active", "superseded", "superseded_by_version", me.clock())
        record.move_skill(me.db, made, "eligible", "active", "owner", me.clock())
    return first, me.row(made)


@pytest.mark.parametrize("reason", ["owner", "live_failure"])
def test_a_version_put_back_without_its_part_is_not_in_use_and_not_said_to_be(me, reason):
    first, second = two_versions(me)
    with store.write(me.db):                       # (the part leaves in the same instant: nothing followed it yet)
        record.move_skill(me.db, me.named["rename"], "active", "quarantined", "review", me.clock())
    out = skills.demote(me.db, second["id"], me.clock(), reason=reason, restore=True)
    assert out == {"rolled_back": second["id"], "restored": None}
    assert me.row(first["id"])["state"] != "active"


@pytest.mark.parametrize("by", ["owner", "validated"])
def test_a_version_that_waits_is_not_put_in_use_without_its_part(me, by):
    word, whole = me.tried()
    leaves(me, "set aside")
    with pytest.raises(Conflict, match="component_inactive"):
        skills.promote(me.db, whole["id"], me.clock(), by=by, cfg=kit.CFG)
    assert word == stands(me, whole)[0] == "eligible"


# ---- a restore -----------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("again", [False, True], ids=["undone", "allowed again"])
def test_a_restored_copy_does_not_show_the_composite_in_use(me, tmp_path, again):
    whole = me.in_use()
    outer = built_on(me, whole)
    archived = checkpoints.create(me.db, me.path, tmp_path / "cps", me.clock())["id"]
    gate.undo(me.db, me.named["rename"], me.clock())
    if again:
        allowed_again(me, "rename")
    checkpoints.restore(me.db, archived, tmp_path / "copy.sqlite", me.clock() + 100)
    with closing(store.open_existing(tmp_path / "copy.sqlite")) as copy:
        rows = [record.skill(copy, r["id"]) for r in (whole, outer)]
        assert [r["state"] for r in rows] == ["quarantined"] * 2 and all(skills._part_taken(copy, r) for r in rows)
        assert not {whole["id"], outer["id"]} & {i["id"] for i in gate.listing(copy, now=me.clock())["items"]}

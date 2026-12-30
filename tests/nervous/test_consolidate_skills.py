"""Two skills in use that do the same become one (CONTINUAL, spec 8.2, 8.5): when that is noticed, what the one that stays
must show first, that a worker killed at any moment leaves both or one, and that nothing either of them did is lost. The
skills, their lessons and their trials are real; a scripted model plays the model."""
import pytest

from composekit import in_place
from nervous_typedkit import FOLDERS, PAIRS, Person, folder, renaming
from neuroscifi.instance import checkpoints, governance, learning_gate as gate, store
from neuroscifi.nervous import learn, record, skills, trials
from test_typed_derived import counting, sorting

SAY = "Kindly rename {} to {}"
FIRST = [renaming(a, b) for a, b in PAIRS]
OTHER = [renaming(a, b, SAY) for a, b in (("a1.md", "b1.md"), ("a2.md", "b2.md"), ("a3.md", "b3.md"))]


class Killed(BaseException):
    """The process died here."""


@pytest.fixture
def me(tmp_path):
    person = Person(tmp_path)
    yield person
    person.db.close()


def free(_db, _operations):
    """A guard that lets everything through."""


def two(me, other=OTHER):
    """Two skills in use for two wordings of one thing, the older first."""
    first = me.learn(FIRST)
    done = [me.ask(*a) for a in other]
    assert [(d.outcome, d.fired) for d in done] == [("verified", False)] * len(other)
    me.sleep("cycle-2")
    (second,) = [r for r in record.skills(me.db, state="active") if r["id"] != first["id"]]
    assert second["lineage"] != first["lineage"] and skills.contract_of(second) == skills.contract_of(first)
    return first, second


def due(me):
    return learn.due_reviews(me.db, me.clock())


def worked(me, *, stop=lambda: False, guard=free):
    """The one due review worked: the word it ended with, None when nothing is due."""
    due(me)
    found = record.reviews(me.db, state="due")
    assert len(found) <= 1
    return learn.review(me.db, found[0]["id"], me.clock(), db_path=me.path, stop=stop, guard=guard) if found else None


def reviews(me):
    return [(r["trigger_word"], r["decision"]) for r in record.reviews(me.db)]


def in_use(me):
    return record.skills(me.db, state="active")


def says_first(me, n, ending="txt"):
    return me.ask(*renaming(f"z{n}.{ending}", f"y{n}.{ending}")).fired


def says_other(me, n, ending="md"):
    return me.ask(*renaming(f"z{n}.{ending}", f"y{n}.{ending}", SAY)).fired


# ---- when it is noticed ------------------------------------------------------------------------------------------------

def test_two_skills_in_use_with_one_contract_open_one_review(me):
    two(me)
    due(me)
    assert reviews(me) == [("near_duplicate", "")]
    due(me)
    assert reviews(me) == [("near_duplicate", "")]


def test_skills_that_do_different_things_open_none(me):
    me.learn(FIRST)
    for a in [folder(n) for n in FOLDERS]:
        me.ask(*a)
    me.sleep("cycle-2")
    assert len(in_use(me)) == 2 and due(me) == [] and reviews(me) == []


def test_two_of_one_class_that_promise_different_things_open_none(me):
    rows = []
    for name, lesson in (("sort", sorting), ("count", counting)):
        for n in (1, 2, 3):
            assert me.ask(*in_place(lesson(n))).outcome == "verified"
        me.sleep("cycle-" + name)
        rows.append(next(r for r in in_use(me) if r["id"] not in {x["id"] for x in rows}))
    assert rows[0]["intent_class"] == rows[1]["intent_class"] and rows[0]["env_class"] == rows[1]["env_class"]
    assert due(me) == [] and reviews(me) == []


def test_without_the_learning_process_nothing_is_joined(me):
    first, second = two(me)
    me.sleep("cycle-3")
    assert reviews(me) == [] and {r["id"] for r in in_use(me)} == {first["id"], second["id"]}


def test_a_skill_the_owner_put_in_use_is_left_as_it_is(me):
    first = me.learn(FIRST)
    for a in OTHER:
        me.ask(*a)
    me.sleep("cycle-2")
    (second,) = [r for r in in_use(me) if r["id"] != first["id"]]
    with store.write(me.db):
        ledger = record.add_ledger(me.db, change=skills.change_words(second), evidence={}, decision="retain",
                                   decided_by="owner", now=me.clock())
        me.db.execute("UPDATE nervous_skills SET ledger_id=? WHERE id=?", (ledger, second["id"]))
    assert due(me) == [] and reviews(me) == []


# ---- what joining does -------------------------------------------------------------------------------------------------

def test_the_older_one_stays_and_answers_both_wordings(me):
    first, second = two(me)
    assert says_other(me, 1)
    assert worked(me) == "consolidate"
    (kept,) = in_use(me)
    assert kept["lineage"] == first["lineage"] and kept["version"] == 2 and kept["body_digest"] == first["body_digest"]
    assert set(kept["body"]["sources"]) | set(kept["body"]["held"]) == {
        e for r in (first, second) for e in (*r["body"]["sources"], *r["body"]["held"])}
    assert (me.skill(first)["state"], me.skill(first)["reason"]) == ("superseded", "superseded_by_version")
    assert (me.skill(second)["state"], me.skill(second)["reason"]) == ("retired", "consolidated")
    assert says_first(me, 2) and says_other(me, 3)
    assert not says_first(me, 4, "csv") and not me.ask(*renaming("z5.txt", "y5.txt", "Please rename {} to {}")).fired
    (held,) = record.reviews(me.db)
    assert held["decision"] == "consolidate" and held["other"] and held["ledger_id"]
    assert me.db.execute("SELECT decision, decided_by FROM improvement_ledger WHERE id=?", (held["ledger_id"],)
                         ).fetchone() == ("revert", "gate")
    assert due(me) == []


def test_the_one_that_stays_has_trials_of_its_own_and_did_the_lessons_of_both(me):
    first, second = two(me)
    assert worked(me) == "consolidate"
    (kept,) = in_use(me)
    ran = record.trials(me.db, kept["id"])
    assert sum(t["kind"] != "regression" and t["passed"] for t in ran) >= 16
    did = {t["subject"] for t in ran if t["kind"] == "regression" and t["passed"]}
    for row in (first, second):
        assert did & {*row["body"]["sources"], *row["body"]["held"]}


def test_the_steps_the_retired_one_performed_leave_the_routes_once(me):
    first, second = two(me)

    def moves():
        return {r[:2]: r[2] for r in me.db.execute("SELECT env_class, verb, n FROM nervous_routes ORDER BY 1, 2")}
    learned = moves()
    assert says_first(me, 1) and says_other(me, 2) and moves() != learned
    me.clock.advance(60)
    assert worked(me) == "consolidate" and moves() == learned


def test_one_that_a_composite_is_built_on_is_the_one_that_stays(me):
    first, second = two(me)
    body = dict(second["body"], uses=[{"skill": second["id"], "lineage": second["lineage"], "version": 1,
                                       "digest": second["body_digest"], "verbs": [0, 0], "steps": [0, 0],
                                       "post": [0, len(second["body"]["post"]) - 1]}])
    built = record.add_skill(me.db, {
        "lineage": "f" * 16, "version": 1, "environment": "files", "env_class": first["env_class"],
        "intent_class": first["intent_class"], "verbs": first["verbs"], "body": body,
        "body_digest": skills.digest_of(body), "support": 2, "origin_device": "home"}, body["sources"], me.clock())
    record.move_skill(me.db, built, "proposed", "eligible", "trials_passed", me.clock())
    record.move_skill(me.db, built, "eligible", "active", "owner", me.clock())       # (as an earlier build let them)
    assert worked(me) == "consolidate"
    assert me.skill(first)["reason"] == "consolidated" and me.skill(second)["state"] == "superseded"
    assert not learn._unresolved(me.db, record.skill(me.db, built))


# ---- when it cannot be done --------------------------------------------------------------------------------------------

def test_when_neither_can_stand_for_both_both_stay_and_it_is_not_tried_again(me, monkeypatch):
    first, second = two(me)
    real, lessons = trials._run, {*first["body"]["sources"], *second["body"]["sources"]}
    monkeypatch.setattr(trials, "_run", lambda body, *a: (False, 1, {"post": 0}) if lessons <= set(body["sources"])
                        else real(body, *a))
    assert worked(me) == "keep"
    assert {r["id"] for r in in_use(me)} == {first["id"], second["id"]}
    assert [r["reason"] for r in record.skills(me.db, state="retired")] == ["trial_failed"] * 2
    assert due(me) == [] and says_first(me, 1) and says_other(me, 2)


def test_a_joined_version_that_does_not_do_a_lesson_of_the_other_is_refused(me, monkeypatch):
    first, second = two(me)
    real = trials.check

    def check(db, row, case, *a, **kw):
        joined = {*first["body"]["sources"], *second["body"]["sources"]} <= set(row["body"]["sources"])
        if joined and case["expect"] == "pass" and case["episode"] in second["body"]["sources"]:
            case = dict(case, body=dict(case["body"], post=[{"p": "file_exists", "path": "never.txt"}]))
        return real(db, row, case, *a, **kw)
    monkeypatch.setattr(trials, "check", check)
    assert worked(me) == "keep" and {r["id"] for r in in_use(me)} == {first["id"], second["id"]}
    assert {r["reason"] for r in record.skills(me.db, state="retired")} == {"regression_failed"}


# ---- a worker that dies ------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("where", ["retire", "supersede", "promote", "decide"])
def test_a_kill_before_the_commit_leaves_both_and_it_is_finished_later(me, monkeypatch, where):
    first, second = two(me)
    name, nth = {"retire": ("move_skill", "consolidated"), "supersede": ("move_skill", "superseded_by_version"),
                 "promote": ("move_skill", "validated"), "decide": ("decide_review", None)}[where]
    real = getattr(record, name)

    def dies(*args, **kw):
        out = real(*args, **kw)
        if nth is None or nth in args:
            raise Killed()
        return out
    with monkeypatch.context() as m:
        m.setattr(record, name, dies)
        try:
            ended = worked(me)
        except Killed:
            ended = "killed"
    assert ended == "killed"
    assert {r["id"] for r in in_use(me)} == {first["id"], second["id"]} and reviews(me) == [("near_duplicate", "")]
    assert me.db.execute("SELECT count(*) FROM improvement_ledger WHERE decision='revert'").fetchone()[0] == 0
    counted = me.db.execute("SELECT count(*) FROM nervous_trials").fetchone()[0]
    assert worked(me) == "consolidate" and len(in_use(me)) == 1
    assert me.db.execute("SELECT count(*) FROM nervous_trials").fetchone()[0] == counted        # nothing is tried twice
    assert len(record.skills(me.db)) == 3


def test_a_kill_after_the_commit_changes_nothing_more(me):
    two(me)
    assert worked(me) == "consolidate"
    before = [(r["id"], r["state"]) for r in record.skills(me.db)]
    (held,) = record.reviews(me.db)
    again = learn.review(me.db, held["id"], me.clock(), db_path=me.path, stop=lambda: False, guard=free)
    assert again == "consolidate" and [(r["id"], r["state"]) for r in record.skills(me.db)] == before


def test_it_gives_way_and_goes_on_from_the_trials_it_ran(me):
    first, second = two(me)
    asked = []
    assert worked(me, stop=lambda: asked.append(1) or len(asked) > 12) == "stopped"
    assert {r["id"] for r in in_use(me)} == {first["id"], second["id"]}
    assert worked(me) == "consolidate" and len(record.skills(me.db)) == 3


def test_a_joined_version_that_waits_is_never_put_in_use_beside_the_other(me, monkeypatch):
    first, second = two(me)
    with monkeypatch.context() as m:
        m.setattr(record, "decide_review", lambda *a, **kw: (_ for _ in ()).throw(Killed()))
        try:
            ended = worked(me)
        except Killed:
            ended = "killed"
    assert ended == "killed" and [r["version"] for r in record.skills(me.db, state="eligible")] == [2]
    me.sleep("cycle-3")                                             # (Sleep promotes whatever the gate lets through)
    assert {r["id"] for r in in_use(me)} == {first["id"], second["id"]} and says_first(me, 1) and says_other(me, 2)


def waiting(me, monkeypatch):
    """Two in use and the version joined from them, which the worker left waiting: (first, second, joined)."""
    first, second = two(me)
    with monkeypatch.context() as m:
        m.setattr(record, "decide_review", lambda *a, **kw: (_ for _ in ()).throw(Killed()))
        with pytest.raises(Killed):
            worked(me)
    (joined,) = record.skills(me.db, state="eligible")
    return first, second, joined


def look(me, row):
    (held,) = record.reviews(me.db, skill_id=row["id"], state="due")
    return learn.review(me.db, held["id"], me.clock(), db_path=me.path, stop=lambda: False, guard=free)


def test_a_joined_version_refused_as_a_duplicate_takes_over_from_both_when_it_is_looked_at(me, monkeypatch):
    first, second, joined = waiting(me, monkeypatch)
    assert learn.promote(me.db, joined["id"], me.clock(), free) == ("inactive", "duplicate")
    assert look(me, joined) == "consolidate" and [r["id"] for r in in_use(me)] == [joined["id"]]
    assert (me.skill(second)["state"], me.skill(second)["reason"]) == ("retired", "consolidated")
    assert [r["id"] for r in skills.absorbed(me.db, joined["lineage"])] == [second["id"]]
    assert says_first(me, 1) and says_other(me, 2)
    for held in record.reviews(me.db, state="due"):                 # (the pair's own, which this one answered)
        learn.review(me.db, held["id"], me.clock(), db_path=me.path, stop=lambda: False, guard=free)
    assert [r["id"] for r in in_use(me)] == [joined["id"]] and due(me) == []


def test_a_waiting_version_with_lessons_of_its_own_is_joined_into_the_one_in_use(me, monkeypatch):
    """The one of its own lineage left use meanwhile, and the other has lessons the waiting one has not."""
    first, second, joined = waiting(me, monkeypatch)
    with store.write(me.db):
        me.db.execute("DELETE FROM nervous_reviews")
    record.move_skill(me.db, first["id"], "active", "quarantined", "review", me.clock())
    more = me.ask(*renaming("a9.ini", "b9.ini", SAY)).episode["id"]
    wider = skills.propose(me.db, dict(second["body"], sources=[more, *second["body"]["sources"]]), me.clock(),
                           again=True, lineage=second["lineage"])
    assert trials.evaluate(me.db, wider, me.clock(), db_path=me.path)["state"] == "eligible"
    with store.write(me.db):                                        # (put in use as the gate would, but for the waiting one)
        record.move_skill(me.db, second["id"], "active", "superseded", "superseded_by_version", me.clock())
        record.move_skill(me.db, wider, "eligible", "active", "validated", me.clock())
    assert learn.promote(me.db, joined["id"], me.clock(), free) == ("inactive", "duplicate")
    assert look(me, joined) == "consolidate"
    (kept,) = in_use(me)
    assert kept["lineage"] == second["lineage"] and {more, *joined["body"]["sources"]} <= set(kept["body"]["sources"])
    assert (me.skill(joined)["state"], me.skill(joined)["reason"]) == ("retired", "consolidated")
    assert says_first(me, 1) and says_other(me, 2)


def test_a_waiting_duplicate_the_join_rule_does_not_take_is_retired(me, monkeypatch):
    first, second, joined = waiting(me, monkeypatch)
    learn.promote(me.db, joined["id"], me.clock(), free)
    (held,) = record.reviews(me.db, skill_id=joined["id"], state="due")
    owners = {e: "Garden" for e in second["body"]["sources"]}
    word = learn.review(me.db, held["id"], me.clock(), db_path=me.path, stop=lambda: False, guard=free,
                        owner=lambda e: owners.get(e["id"]))
    assert word == "retire" and me.skill(joined)["reason"] == "consolidated"
    assert {r["id"] for r in in_use(me)} == {first["id"], second["id"]}


@pytest.mark.parametrize("where", ["_stays_quiet", "_joined"])
def test_an_undo_while_a_duplicate_is_being_joined_wins(me, monkeypatch, where):
    _first, _second, joined = waiting(me, monkeypatch)
    learn.promote(me.db, joined["id"], me.clock(), free)
    real = learn._stays_quiet if where == "_stays_quiet" else lambda *a: None

    def undone(*a):
        gate.undo(me.db, joined["id"], me.clock())
        return real(*a)
    monkeypatch.setattr(learn, where, undone)
    assert look(me, joined) == "stopped"
    assert (me.skill(joined)["state"], me.skill(joined)["reason"]) == ("retired", "owner")


@pytest.mark.parametrize("looked_at", [False, True])
def test_the_owner_may_undo_a_duplicate_before_and_after_it_is_looked_at(me, monkeypatch, looked_at):
    _first, _second, joined = waiting(me, monkeypatch)
    learn.promote(me.db, joined["id"], me.clock(), free)
    if looked_at:
        with monkeypatch.context() as m:
            m.setattr(learn, "_twin", lambda *a: None)
            assert look(me, joined) == "retire"
    gate.undo(me.db, joined["id"], me.clock())
    assert (me.skill(joined)["state"], me.skill(joined)["reason"]) == ("retired", "consolidated" if looked_at else "owner")
    assert record.reviews(me.db, skill_id=joined["id"], state="due") == []
    assert skills.propose(me.db, joined["body"], me.clock(), lineage="e" * 16) is None \
        or skills._unsupported(me.db, record.skills(me.db, lineage="e" * 16)[0]).startswith("undone")


# ---- what the retired one alone could do -------------------------------------------------------------------------------

def test_a_case_only_the_retired_one_knew_stays_among_what_the_other_must_do(me):
    first, second = two(me, [renaming(f"a{n}.txt", f"b{n}.txt", SAY) for n in range(3)])      # (names of no new kind)
    assert worked(me) == "consolidate"
    theirs = {*second["body"]["sources"], *second["body"]["held"]}
    for n, ending in enumerate(("ini", "ini", *["csv"] * 4)):        # newer lessons of the first wording, two of them rarer
        assert me.ask(*renaming(f"c{n}.{ending}", f"d{n}.{ending}")).outcome == "verified"
        me.clock.advance(60)
    me.sleep("cycle-3")
    (kept,) = in_use(me)
    assert kept["version"] == 3 and kept["lineage"] == first["lineage"]
    assert says_first(me, 1, "csv") and says_other(me, 2, "txt") and says_first(me, 3)
    cases = {kind: [c["episode"] for c in learn.regression_set(me.db, kept) if c["kind"] == kind]
             for kind in ("history", "rare")}
    assert not theirs & set(cases["history"]) and theirs & set(cases["rare"]) and len(cases["rare"]) <= 2


def test_undoing_the_joined_one_takes_both_back_for_good(me, tmp_path):
    first, second = two(me)
    archive = checkpoints.create(me.db, me.path, tmp_path / "cps", me.clock())["id"]
    assert worked(me) == "consolidate"
    (kept,) = in_use(me)
    gate.undo(me.db, kept["id"], me.clock())
    assert in_use(me) == [] and not says_first(me, 1) and not says_other(me, 2)
    for row in (first, second):
        assert skills.propose(me.db, row["body"], me.clock(), lineage=row["lineage"]) is None
    checkpoints.restore(me.db, archive, tmp_path / "copy.sqlite", me.clock() + 100)
    copy = store.open_existing(tmp_path / "copy.sqlite")
    try:
        assert record.skills(copy, state="active") == []
    finally:
        copy.close()


def test_forgetting_a_lesson_of_the_one_that_stayed_lets_the_other_be_learned_again(me):
    _first, second = two(me)
    assert worked(me) == "consolidate"
    lesson = next(e for e in _first["body"]["sources"])
    governance.forget_research(me.db, record.episode(me.db, lesson)["task_id"], me.clock())
    assert in_use(me) == [] and not says_other(me, 1)
    me.sleep("cycle-3")
    (back,) = in_use(me)
    assert (back["lineage"], back["body_digest"]) == (second["lineage"], second["body_digest"])
    assert says_other(me, 2) and not says_first(me, 3)


def test_one_skill_takes_in_two_others_at_most(me):
    two(me)
    assert worked(me) == "consolidate"
    for n, said in enumerate(("Please rename {} to {}", "Now rename {} to {}")):
        assert [me.ask(*renaming(f"m{n}{k}.txt", f"o{n}{k}.txt", said)).fired for k in range(3)] == [False] * 3
        me.sleep(f"cycle-{n + 3}")
        assert len(in_use(me)) == 2
        assert worked(me) == ("consolidate" if n == 0 else "keep")
    assert len(in_use(me)) == 2 and due(me) == []
    (kept,) = [r for r in in_use(me) if r["version"] > 1]
    assert len(skills.absorbed(me.db, kept["lineage"])) == 2


def test_a_lesson_the_owner_took_back_is_not_asked_of_a_new_version(me):
    row = me.learn([*FIRST[:2], renaming("todo.md", "done.md")])               # (the newest, and the only one of its kind)
    lesson = row["body"]["sources"][0]
    left = [e for e in (*row["body"]["sources"], *row["body"]["held"]) if e != lesson]
    made = skills.propose(me.db, dict(row["body"], pre=[], sources=left, held=[]), me.clock(), lineage=row["lineage"])
    assert trials.evaluate(me.db, made, me.clock(), db_path=me.path)["state"] == "eligible"
    with store.write(me.db):
        gate.refuse(me.db, f"skill.{row['lineage']}.{lesson}")
    assert learn.promote(me.db, made, me.clock(), free) == ("promote", "validated")
    assert lesson not in {t["subject"] for t in record.trials(me.db, made) if t["kind"] == "regression"}

"""A skill in use is looked at again instead of being dropped (CONTINUAL L7, spec 8): what opens a review, what a review
decides and does, and that nothing a review stopped comes back by itself. The skills, their lessons, the archives and the
restores are real; a scripted model plays the model."""
import pytest

from nervous_typedkit import FOLDERS, PAIRS, Person, folder, move, renaming
from neuroscifi.instance import checkpoints, governance, learning_gate as gate, store
from neuroscifi.nervous import consolidate, learn, predicates, record, regulation, skills, trials, vocab

DAY = 86400.0
RENAMES = [renaming(a, b) for a, b in PAIRS]


@pytest.fixture
def me(tmp_path):
    person = Person(tmp_path)
    yield person
    person.db.close()


def free(_db, _operations):
    """A guard that lets everything through."""


def worked(me, trigger=None, *, stop=lambda: False, guard=free):
    """The one due review worked (opened first with `trigger`): the word it ended with."""
    if trigger:
        (row,) = record.skills(me.db, state="active")
        record.add_review(me.db, row["id"], trigger, me.clock())
    due = record.reviews(me.db, state="due")
    assert len(due) == 1
    return learn.review(me.db, due[0]["id"], me.clock(), db_path=me.path, stop=stop, guard=guard)


def stands(me, row):
    now = me.skill(row)
    return now["state"], now["reason"]


def reviews(me, state=None):
    return [(r["trigger_word"], r["decision"]) for r in record.reviews(me.db, state=state)]


def breaks(monkeypatch):
    monkeypatch.setattr(trials, "_run", lambda *a: (False, 1, {"post": 0}))


def fires(me, n=7):
    return me.ask(*renaming(f"z{n}.txt", f"y{n}.txt")[:3], [move(f"z{n}.txt", f"y{n}.txt")]).fired


def last_ledger(me):
    return me.db.execute("SELECT decision, decided_by FROM improvement_ledger ORDER BY id DESC LIMIT 1").fetchone()


def moves(me):
    return {r[:2]: r[2] for r in me.db.execute("SELECT env_class, verb, n FROM nervous_routes ORDER BY 1, 2")}


# ---- what opens one ----------------------------------------------------------------------------------------------------

def test_an_idle_skill_is_reviewed_once_a_stretch_and_again_after_the_next(me):
    row = me.learn(RENAMES)

    def passes():
        return consolidate.run_pass(me.db, me.clock(), consolidate.Budget(600), parts=("retire",))["parts"]["retire"]
    me.clock.advance(181 * DAY)
    assert passes().get("inactive") == 1 and reviews(me) == [("inactive", "")]
    assert "inactive" not in passes()                                                  # it is due already
    assert worked(me) in ("keep", "retest") and stands(me, row)[0] == "active"
    me.clock.advance(DAY)
    assert "inactive" not in passes() and len(reviews(me)) == 1
    me.clock.advance(180 * DAY)
    assert passes().get("inactive") == 1 and len(reviews(me)) == 2


def test_the_old_way_is_one_constant(me, monkeypatch):
    row = me.learn(RENAMES)
    assert consolidate.INACTIVITY_RETIRES is False
    monkeypatch.setattr(consolidate, "INACTIVITY_RETIRES", True)
    me.clock.advance(181 * DAY)
    rec = consolidate.run_pass(me.db, me.clock(), consolidate.Budget(600), parts=("retire",))
    assert stands(me, row) == ("retired", "decayed") and rec["decayed"] == [row["id"]] and reviews(me) == []
    assert last_ledger(me) == ("revert", "gate")


def test_uses_that_end_unverified_again_and_again_open_one(me):
    row = me.learn(RENAMES)
    for _ in range(skills.DEMOTE_STREAK):
        skills.record_use(me.db, row["id"], None, me.clock())
    assert stands(me, row) == ("rolled_back", "live_failure") and reviews(me) == [("live_failure", "")]
    assert worked(me) == "revert"
    assert stands(me, row) == ("rolled_back", "live_failure") and record.skills(me.db, state="active") == []


def test_a_lesson_the_owner_took_back_opens_one_that_stops_the_skill(me):
    row = me.learn(RENAMES)
    assert learn.due_reviews(me.db, me.clock()) == []
    with store.write(me.db):
        gate.refuse(me.db, f"skill.{row['lineage']}.{row['body']['sources'][0]}")
    assert [d["skill"] for d in learn.due_reviews(me.db, me.clock())] == [row["id"]]
    assert reviews(me) == [("evidence_changed", "")]
    assert worked(me) == "quarantine" and stands(me, row) == ("quarantined", "review")


@pytest.mark.parametrize("gone", ["operation", "check"])
def test_an_operation_or_a_check_that_is_no_longer_offered_opens_one_that_stops_the_skill(me, monkeypatch, gone):
    row = me.learn(RENAMES)
    if gone == "operation":
        monkeypatch.setattr(vocab, "OPERATIONS", {
            level: tuple(op for op in ops if op != "move_path") for level, ops in vocab.OPERATIONS.items()})
    else:
        monkeypatch.setattr(predicates, "PREDICATES", {
            name: spec for name, spec in predicates.PREDICATES.items() if name != "file_absent"})
    assert [d["skill"] for d in learn.due_reviews(me.db, me.clock())] == [row["id"]]
    assert reviews(me) == [("dependency_changed", "")]
    assert worked(me) == "quarantine" and stands(me, row) == ("quarantined", "dependency")


def test_a_part_that_is_no_longer_there_opens_one_for_what_is_built_on_it(me):
    row = me.learn(RENAMES)
    body = dict(row["body"], uses=[{"skill": row["id"], "lineage": row["lineage"], "version": 1, "digest": "0" * 64}])
    built = record.add_skill(me.db, {
        "lineage": "f" * 16, "version": 1, "environment": "files", "env_class": row["env_class"],
        "intent_class": row["intent_class"], "verbs": row["verbs"], "body": body, "body_digest": skills.digest_of(body),
        "support": 2, "origin_device": "home"}, body["sources"], me.clock())
    record.move_skill(me.db, built, "proposed", "eligible", "trials_passed", me.clock())
    record.move_skill(me.db, built, "eligible", "active", "owner", me.clock())       # (as an earlier build let them)
    assert [d["skill"] for d in learn.due_reviews(me.db, me.clock())] == [built]
    assert worked(me) == "quarantine" and record.skill(me.db, built)["reason"] == "dependency"
    assert stands(me, row)[0] == "active"


def test_a_version_a_forget_puts_back_is_reviewed_and_needs_trials_of_its_own(me):
    first = me.learn(RENAMES)
    taught = me.ask(*renaming("a1.md", "b1.md"))
    me.sleep("cycle-2")
    (second,) = record.skills(me.db, state="active")
    assert second["version"] == 2
    governance.forget_research(me.db, taught.task, me.clock())
    assert stands(me, first) == ("active", "restored_by_rollback") and reviews(me) == [("evidence_changed", "")]
    with store.write(me.db):                                      # as one put back before a forget asked for its passes
        me.db.execute("DELETE FROM nervous_trials WHERE skill_id=? AND kind='sandbox'", (first["id"],))
    assert worked(me) == "quarantine" and stands(me, first) == ("quarantined", "review")
    me.clock.advance(2 * DAY)
    assert worked(me) == "retest" and stands(me, first) == ("active", "revalidated")


# ---- what one decides --------------------------------------------------------------------------------------------------

def test_a_skill_that_still_does_its_lessons_is_kept_and_the_figures_are_written(me):
    row = me.learn(RENAMES)
    spent = []
    assert worked(me, "overdue", guard=lambda _db, n: spent.append(n)) == "keep"
    assert stands(me, row) == ("active", "validated")
    (held,) = record.reviews(me.db)
    ran = [t for t in record.trials(me.db, row["id"]) if t["kind"] == "regression"]
    assert held["figures"]["history"] == len(ran) == 3 and all(t["passed"] for t in ran)
    assert sum(spent) == 3 * len(row["body"]["steps"])                                 # each a run in a copy, paid for
    me.clock.advance(31 * DAY)
    assert worked(me, "overdue") == "retest"                              # its last pass on a copy is over 30 days old


def test_a_failed_case_stops_the_skill_at_once_and_the_model_does_the_task(me, monkeypatch):
    row = me.learn(RENAMES)
    assert fires(me, 1)
    with monkeypatch.context() as m:
        breaks(m)
        assert worked(me, "inactive") == "quarantine"
    assert stands(me, row) == ("quarantined", "review") and last_ledger(me) == ("revert", "gate")
    assert me.skill(row)["body"] == row["body"]                                        # nothing is deleted
    out = me.ask(*renaming("z2.txt", "y2.txt"))
    assert not out.fired and out.outcome == "verified" and out.calls > 1
    assert reviews(me) == [("inactive", "quarantine"), ("inactive", "")]               # and one retest is owed
    (again,) = learn.due_reviews(me.db, me.clock())
    assert again["not_before"] >= record.reviews(me.db, state="due")[0]["opened_at"] + DAY


def test_a_failed_retest_is_enough(me, monkeypatch):
    """The variants it never met are no part of the set: what the retest found is not asked again."""
    row = me.learn(RENAMES)
    with monkeypatch.context() as m:
        breaks(m)
        assert learn.retest(me.db, row["id"], learn.unmet(me.db, row["id"]), me.clock(), db_path=me.path,
                            stop=lambda: False, guard=free) == "lost"
    assert worked(me, "overdue") == "quarantine" and stands(me, row) == ("quarantined", "review")


def test_a_request_it_should_have_stayed_quiet_on_stops_it(me, monkeypatch):
    row = me.learn(RENAMES)
    near = me.ask(*renaming("late.txt", "later.txt", "Please rename the file {} to {}"))
    assert near.quiet
    monkeypatch.setattr(skills, "_worded", lambda *a: True)
    assert worked(me, "inactive") == "quarantine" and stands(me, row)[0] == "quarantined"


def test_a_skill_with_nothing_left_to_try_it_on_is_stopped(me, monkeypatch):
    row = me.learn(RENAMES)
    monkeypatch.setattr(learn, "regression_set", lambda db, row: [])
    assert worked(me, "inactive") == "quarantine" and stands(me, row)[0] == "quarantined"


@pytest.mark.parametrize("left, said", [("retired", "retire"), ("superseded", "upgrade"), ("rolled_back", "revert")])
def test_a_review_of_a_skill_that_left_use_says_what_became_of_it(me, left, said):
    row = me.learn(RENAMES)
    record.add_review(me.db, row["id"], "inactive", me.clock())
    reason = {"retired": "obsolete", "superseded": "superseded_by_version", "rolled_back": "live_failure"}[left]
    record.move_skill(me.db, row["id"], "active", left, reason, me.clock())
    assert worked(me) == said and stands(me, row) == (left, reason)
    assert reviews(me) == [("inactive", said)]


# ---- a case of another skill ---------------------------------------------------------------------------------------------

SAY = "Kindly rename {} to {}"


def three(me):
    """Three skills in use in one place, for three wordings of one thing."""
    rows = [me.learn(RENAMES)]
    for n, said in enumerate((SAY, "Now rename {} to {}"), 2):
        for a, b in (("a1.txt", "b1.txt"), ("a2.txt", "b2.txt"), ("a3.txt", "b3.txt")):
            assert me.ask(*renaming(f"{n}{a}", f"{n}{b}", said)).outcome == "verified"
        me.sleep(f"cycle-{n}")
        rows.append(next(r for r in record.skills(me.db, state="active") if r["id"] not in {x["id"] for x in rows}))
    return rows


def look(me, row, trigger=None):
    """A review of this skill worked."""
    if trigger:
        record.add_review(me.db, row["id"], trigger, me.clock())
    (due,) = record.reviews(me.db, skill_id=row["id"], state="due")
    return learn.review(me.db, due["id"], me.clock(), db_path=me.path, stop=lambda: False, guard=free)


def fail_where(monkeypatch, which):
    """The cases `which(case, row)` says fail."""
    real = trials.check
    monkeypatch.setattr(trials, "check", lambda db, row, case, *a, **kw: real(db, row, dict(case, body=dict(
        case["body"], post=[{"p": "file_exists", "path": "never.txt"}])) if which(case, row) else case, *a, **kw))


def test_a_broken_neighbour_is_reviewed_itself_and_the_sound_skill_is_kept(me, monkeypatch):
    sound, broken, other = three(me)
    lessons = {*broken["body"]["sources"], *broken["body"]["held"]}
    fail_where(monkeypatch, lambda case, row: case["episode"] in lessons)
    assert look(me, sound, "inactive") == "keep" and stands(me, sound)[0] == "active"
    assert me.skill(sound)["regressions_failed"] == 0 and me.skill(broken)["regressions_failed"] == 1
    assert [(r["skill_id"], r["trigger_word"]) for r in record.reviews(me.db, state="due")] == [(broken["id"], "overdue")]
    assert look(me, broken) == "quarantine" and stands(me, broken) == ("quarantined", "review")
    assert stands(me, sound)[0] == stands(me, other)[0] == "active"


def test_a_neighbour_that_fails_twice_has_one_review_due(me, monkeypatch):
    sound, broken, other = three(me)
    lessons = {*broken["body"]["sources"], *broken["body"]["held"]}
    fail_where(monkeypatch, lambda case, row: case["episode"] in lessons)
    look(me, sound, "inactive"), look(me, other, "inactive")
    assert [r["skill_id"] for r in record.reviews(me.db, state="due")] == [broken["id"]]


def test_skills_that_fail_only_beside_each_other_are_each_looked_at_once(me, monkeypatch):
    rows = three(me)
    fail_where(monkeypatch, lambda case, row: case["kind"] == "control")
    record.add_review(me.db, rows[0]["id"], "inactive", me.clock())
    worked_on = []
    while (due := record.reviews(me.db, state="due")) and len(worked_on) < 20:
        me.clock.advance(60)
        worked_on.append(due[0]["skill_id"])
        assert learn.review(me.db, due[0]["id"], me.clock(), db_path=me.path, stop=lambda: False, guard=free) == "keep"
    assert sorted(worked_on) == sorted(r["id"] for r in rows)
    assert {stands(me, r)[0] for r in rows} == {"active"}
    me.clock.advance(DAY)                                               # (a later look may ask for them again)
    look(me, rows[0], "overdue")
    assert record.reviews(me.db, state="due")


def test_the_case_of_a_neighbour_is_one_its_own_review_tries(me):
    rows = three(me)
    for case in learn.regression_set(me.db, rows[0]):
        if case["kind"] == "control":
            own = next(c for c in learn.regression_set(me.db, me.skill({"id": case["skill"]})) if c["kind"] == "history")
            assert (own["episode"], own["digest"]) == (case["episode"], case["digest"])


# ---- the two ways out ----------------------------------------------------------------------------------------------------

def quarantined(me, monkeypatch, trigger="inactive"):
    row = me.learn(RENAMES)
    assert fires(me, 1)
    with monkeypatch.context() as m:
        breaks(m)
        assert worked(me, trigger) == "quarantine"
    me.clock.advance(2 * DAY)
    return row


def test_new_passes_on_copies_and_the_gate_bring_it_back(me, monkeypatch):
    row = quarantined(me, monkeypatch)
    before = learn.unmet(me.db, row["id"])
    assert worked(me) == "retest" and stands(me, row) == ("active", "revalidated")
    assert last_ledger(me) == ("retain", "gate")
    fresh = [t for t in record.trials(me.db, row["id"]) if t["kind"] == "sandbox"][before:]
    assert len(fresh) == 5 and all(t["passed"] for t in fresh)
    assert reviews(me, "due") == [] and fires(me)


def test_a_second_failure_retires_it(me, monkeypatch):
    row = quarantined(me, monkeypatch)
    breaks(monkeypatch)
    assert worked(me) == "retire" and stands(me, row) == ("retired", "review")
    assert reviews(me) == [("inactive", "quarantine"), ("inactive", "retire")] and me.skill(row)["body"]


def test_the_lessons_alone_do_not_bring_it_back_without_new_passes(me, monkeypatch):
    row = quarantined(me, monkeypatch)
    monkeypatch.setattr(learn, "retest", lambda *a, **kw: "lost")
    assert worked(me) == "retire" and stands(me, row) == ("retired", "review")


def test_passes_alone_do_not_bring_back_what_the_gate_refuses(me, monkeypatch):
    row = quarantined(me, monkeypatch)
    with store.write(me.db):
        gate.refuse(me.db, f"skill.{row['lineage']}")
    assert worked(me) == "retire" and stands(me, row) == ("retired", "review")


def test_it_does_not_come_back_beside_a_version_put_in_use_since(me, monkeypatch):
    row = quarantined(me, monkeypatch)
    newer = skills.propose(me.db, dict(row["body"], pre=[]), me.clock()) or pytest.fail("no other body")
    record.move_skill(me.db, newer, "proposed", "eligible", "trials_passed", me.clock())
    skills.promote(me.db, newer, me.clock())
    assert worked(me) == "retire"
    assert [r["id"] for r in record.skills(me.db, state="active")] == [newer]


def test_the_owner_may_end_what_a_review_stopped(me, monkeypatch):
    row = quarantined(me, monkeypatch)
    before = moves(me)
    assert skills.retire(me.db, row["id"], me.clock()) == {"retired": row["id"]}
    assert stands(me, row) == ("retired", "owner") and moves(me) == before
    assert worked(me) == "retire" and stands(me, row) == ("retired", "owner")          # the review has nothing to do


# ---- its steps leave the routes once -----------------------------------------------------------------------------------------

def test_the_steps_it_performed_are_taken_back_once(me, monkeypatch):
    row = me.learn(RENAMES)
    learned = moves(me)
    assert fires(me, 1) and fires(me, 2)
    assert moves(me) != learned
    with monkeypatch.context() as m:
        breaks(m)
        assert worked(me, "inactive") == "quarantine"
    assert moves(me) == learned
    me.clock.advance(2 * DAY)
    assert worked(me) == "retest" and moves(me) == learned
    assert fires(me, 3) and moves(me) != learned
    with monkeypatch.context() as m:
        breaks(m)
        assert worked(me, "inactive") == "quarantine"
        assert moves(me) == learned
        me.clock.advance(2 * DAY)
        assert worked(me) == "retire"
    assert moves(me) == learned and stands(me, row) == ("retired", "review")


def test_the_owners_retirement_after_a_return_takes_back_only_the_steps_since(me, monkeypatch):
    row = me.learn(RENAMES)
    learned = moves(me)
    assert fires(me, 1)
    with monkeypatch.context() as m:
        breaks(m)
        worked(me, "inactive")
    me.clock.advance(2 * DAY)
    assert worked(me) == "retest" and fires(me, 2)
    skills.retire(me.db, row["id"], me.clock())
    assert moves(me) == learned


# ---- stopped in the middle ------------------------------------------------------------------------------------------------------

def test_a_review_that_gives_way_goes_on_from_the_cases_it_ran(me):
    row = me.learn(RENAMES)
    ran = []

    def guard(_db, n):
        ran.append(n) if n else None
    assert worked(me, "inactive", stop=lambda: len(ran) >= 1, guard=guard) == "stopped"
    assert reviews(me) == [("inactive", "")] and stands(me, row)[0] == "active" and len(ran) == 1
    assert worked(me, guard=guard) in ("keep", "retest") and len(ran) == 3


def test_a_review_the_day_has_no_room_for_decides_nothing(me):
    row = me.learn(RENAMES)

    def guard(_db, n):
        if n:
            raise learn.Spent()
    assert worked(me, "inactive", guard=guard) == "budget"
    assert reviews(me) == [("inactive", "")] and stands(me, row) == ("active", "validated")
    assert not [t for t in record.trials(me.db, row["id"]) if t["kind"] == "regression"]


def test_a_worker_that_lost_the_step_decides_nothing(me, monkeypatch):
    row = me.learn(RENAMES)
    breaks(monkeypatch)
    asked = []

    def guard(_db, n):
        asked.append(n)
        if len(asked) > 1:
            raise RuntimeError("no longer held")
    with pytest.raises(RuntimeError):
        worked(me, "inactive", guard=guard)
    assert stands(me, row) == ("active", "validated") and reviews(me) == [("inactive", "")]


# ---- a restore ----------------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("ended", ["quarantined", "retired", "rolled_back"])
def test_a_restore_never_brings_a_stopped_skill_back(me, tmp_path, monkeypatch, ended):
    row = me.learn(RENAMES)
    archived = checkpoints.create(me.db, me.path, tmp_path / "cps", me.clock())["id"]
    if ended == "rolled_back":
        for _ in range(skills.DEMOTE_STREAK):
            skills.record_use(me.db, row["id"], None, me.clock())
        assert worked(me) == "revert"
    else:
        with monkeypatch.context() as m:
            breaks(m)
            assert worked(me, "inactive") == "quarantine"
            if ended == "retired":
                me.clock.advance(2 * DAY)
                assert worked(me) == "retire"
    checkpoints.restore(me.db, archived, tmp_path / "copy.sqlite", me.clock() + 100)
    copy = store.open_existing(tmp_path / "copy.sqlite")
    try:
        assert record.skill(copy, row["id"])["state"] == ended and record.skills(copy, state="active") == []
        assert [(r["trigger_word"], r["decision"]) for r in record.reviews(copy)] == reviews(me)
    finally:
        copy.close()


def test_a_skill_a_restore_set_aside_has_its_steps_taken_back_and_may_be_ended(me, tmp_path):
    row = me.learn(RENAMES)
    learned = moves(me)
    assert fires(me, 1)
    archived = checkpoints.create(me.db, me.path, tmp_path / "cps", me.clock())["id"]
    with store.write(me.db):
        gate.refuse(me.db, f"skill.{row['lineage']}")
    checkpoints.restore(me.db, archived, tmp_path / "copy.sqlite", me.clock() + 100)
    copy = store.open_existing(tmp_path / "copy.sqlite")
    try:
        assert record.skill(copy, row["id"])["state"] == "quarantined"
        assert {r[:2]: r[2] for r in copy.execute("SELECT env_class, verb, n FROM nervous_routes")} == learned
        (due,) = record.reviews(copy, state="due")
        assert learn.review(copy, due["id"], me.clock() + 200, db_path=tmp_path / "copy.sqlite", stop=lambda: False,
                            guard=free) == "retire"
        assert record.skill(copy, row["id"])["state"] == "retired"
    finally:
        copy.close()


# ---- regulation reads the reviews ------------------------------------------------------------------------------------------------------

def test_a_lineage_an_idle_review_retired_and_that_was_learned_again_counts_as_forgotten_too_soon(me, monkeypatch):
    row = quarantined(me, monkeypatch)
    breaks(monkeypatch)
    assert worked(me) == "retire"
    until = me.clock() + 31 * DAY
    assert regulation._reinduced_share(me.db, until - 30 * DAY, until) == (0.0, 1)
    me.clock.advance(DAY)
    again = skills.propose(me.db, row["body"], me.clock())
    assert me.skill({"id": again})["reason"] == "recovered"
    assert regulation._reinduced_share(me.db, until - 30 * DAY, until) == (1.0, 1)


def test_another_kind_of_skill_is_reviewed_the_same(me):
    row = me.learn([folder(name) for name in FOLDERS])
    assert worked(me, "inactive") in ("keep", "retest") and stands(me, row)[0] == "active"

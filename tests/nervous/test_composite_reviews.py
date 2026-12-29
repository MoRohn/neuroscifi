"""A composite with no whole-request lesson of its own (CONTINUAL, spec 6.7, 8.2, 8.4): what it must still do comes from its
components' lessons, put in one place and done as a whole, so an idle review of a sound one moves nothing, one that fails is
set aside, it follows its parts to their newer versions, and it stops when a part it pins has nothing left in use. The
skills, their lessons and their trials are real; a scripted model plays the model."""
import pytest

import composekit as kit
from composekit import trip
from nervous_typedkit import renaming
from neuroscifi.nervous import learn, record, skills, trials


@pytest.fixture(scope="module")
def learned(tmp_path_factory):
    return kit.teach(tmp_path_factory.mktemp("taught"))


@pytest.fixture
def me(learned, tmp_path):
    asked = kit.Asked(learned, tmp_path)
    yield asked
    asked.db.close()


def free(_db, _operations):
    """A guard that lets everything through."""


def worked(me, row, trigger=None):
    """The one due review of a skill worked (opened first with `trigger`): its word, None when none is due."""
    if trigger:
        record.add_review(me.db, row["id"], trigger, me.clock())
    learn.due_reviews(me.db, me.clock())
    due = record.reviews(me.db, skill_id=row["id"], state="due")
    return learn.review(me.db, due[0]["id"], me.clock(), db_path=me.path, stop=lambda: False, guard=free) if due else None


def stands(me, row):
    now = me.row(row["id"])
    return now["state"], now["reason"]


def cases(me, row, kind="history"):
    return [c for c in learn.regression_set(me.db, me.row(row["id"])) if c["kind"] == kind]


def did(me, skill_id):
    return [t for t in record.trials(me.db, skill_id) if t["kind"] == "regression"]


def replaced(me, name, **changed):
    """A newer version of a component, by trials of its own and the gate."""
    part = me.row(name)
    made = skills.propose(me.db, dict(part["body"], **(changed or {"pre": []})), me.clock(), lineage=part["lineage"])
    assert trials.evaluate(me.db, made, me.clock(), db_path=me.path)["state"] == "eligible"
    assert learn.promote(me.db, made, me.clock(), free)[0] == "promote"
    return record.skill(me.db, made)


def fails(monkeypatch, which):
    real = trials._run
    monkeypatch.setattr(trials, "_run", lambda body, *a: (False, 1, {"post": 0}) if which(body) else real(body, *a))


def used(me):
    out = me.ask(*trip())
    assert out.outcome == "verified" and (me.ws / "b.txt").exists()
    return out.episode["skill_id"]


# ---- an idle review --------------------------------------------------------------------------------------------------------

def test_an_idle_review_of_a_sound_composite_moves_nothing(me):
    whole = me.in_use()
    assert not any(trials.usable(me.db, whole["body"], e) for e in whole["body"]["sources"])      # no lesson of its own
    before = [(r["id"], r["state"]) for r in record.skills(me.db)]
    assert worked(me, whole, "inactive") in ("keep", "retest")
    assert [(r["id"], r["state"]) for r in record.skills(me.db)] == before and used(me) == whole["id"]
    (held,) = record.reviews(me.db, skill_id=whole["id"])
    assert held["figures"]["history"] == learn.CASES["history"]


def test_its_cases_are_its_components_lessons_done_as_a_whole_each_once(me):
    whole = me.in_use()
    lessons = {e for pin in whole["body"]["uses"] for e in record.skill_sources(me.db, pin["skill"])}
    history = cases(me, whole)
    assert 0 < len(history) <= learn.CASES["history"] and {c["episode"] for c in history} <= lessons
    assert len({trials.case_id("r", c) for c in history}) == len(history) and cases(me, whole) == history
    worked(me, whole, "inactive")
    ran = [t for t in did(me, whole["id"]) if t["detail"].get("components") == 2]
    assert len(ran) == len(history) and all(t["passed"] and t["detail"]["reached"] == 2 for t in ran)


def test_one_that_fails_as_a_whole_is_set_aside_and_the_model_does_the_task(me, monkeypatch):
    whole = me.in_use()
    with monkeypatch.context() as m:
        fails(m, lambda body: body["uses"])
        assert worked(me, whole, "inactive") == "quarantine"
    assert stands(me, whole) == ("quarantined", "review") and used(me) is None
    assert all(me.row(name)["state"] == "active" for name in me.named)


def test_one_whose_request_was_done_in_another_order_than_its_own_is_sound_too(me):
    said, files, goal, calls = trip()
    asked = me.ask(said, files, goal, calls[::-1])
    made, word = learn.combine(me.db, [asked.episode["id"]], me.clock(), free)
    assert word == "induced"
    assert trials.evaluate(me.db, made, me.clock(), db_path=me.path)["state"] == "eligible"
    assert learn.promote(me.db, made, me.clock(), free)[0] == "promote"
    whole = record.skill(me.db, made)
    assert not trials.usable(me.db, whole["body"], asked.episode["id"])
    assert worked(me, whole, "inactive") in ("keep", "retest") and used(me) == made


def test_what_is_built_on_a_component_is_tried_with_it_and_a_failure_of_its_own_is_its_own(me, monkeypatch):
    whole = me.in_use()
    (case,) = cases(me, me.row("rename"), "downstream")
    assert case["digest"] == whole["body_digest"]
    fails(monkeypatch, lambda body: body["uses"])
    assert worked(me, me.row("rename"), "inactive") in ("keep", "retest") and me.row("rename")["state"] == "active"
    (due,) = record.reviews(me.db, state="due")
    assert due["skill_id"] == whole["id"]
    assert worked(me, whole) == "quarantine" and stands(me, whole) == ("quarantined", "review")


def grown(me, name="rename"):
    """A newer version of a component with the same body and one lesson more: (its row, the lesson)."""
    part = me.row(name)
    lesson = me.ask(*kit.in_place(renaming("new.md", "newer.md"))).episode["id"]
    body = dict(part["body"], held=[lesson, *part["body"]["held"]])
    made = skills.propose(me.db, body, me.clock(), again=True, lineage=part["lineage"])
    assert trials.evaluate(me.db, made, me.clock(), db_path=me.path)["state"] == "eligible"
    assert learn.promote(me.db, made, me.clock(), free)[0] == "promote"
    return record.skill(me.db, made), lesson


@pytest.mark.parametrize("alone", [True, False], ids=["only on the new lesson", "everywhere"])
def test_a_composite_that_fails_only_on_what_a_newer_part_brought_counts_against_the_part(me, monkeypatch, alone):
    whole = me.in_use()
    newer, lesson = grown(me)
    assert newer["body_digest"] == me.row("rename")["body_digest"]
    (case,) = cases(me, newer, "downstream")
    assert lesson in case["base"]["lessons"]
    real = trials._run
    monkeypatch.setattr(trials, "_run", lambda body, plan, *a: (False, 1, {"post": 0}) if body["uses"] and (
        not alone or "new.md" in str(plan)) else real(body, plan, *a))
    word = worked(me, newer, "inactive")
    due = {r["skill_id"] for r in record.reviews(me.db, state="due")}
    if alone:
        assert word == "quarantine" and stands(me, newer) == ("quarantined", "review")
        assert stands(me, whole) == ("quarantined", "dependency") and due == {newer["id"], whole["id"]}    # (it waits)
    else:
        assert word in ("keep", "retest") and stands(me, newer)[0] == "active" and due == {whole["id"]}


# ---- its parts change ------------------------------------------------------------------------------------------------------

def test_it_moves_to_the_newer_version_of_a_part_by_trials_of_its_own_and_the_old_ones_cases(me):
    whole = me.in_use()
    newer = replaced(me, "rename")
    assert used(me) is None                                         # never on the version that is no longer in use
    assert worked(me, whole) == "upgrade" and stands(me, whole) == ("superseded", "superseded_by_version")
    (now,) = record.skills(me.db, lineage=whole["lineage"], state="active")
    assert {pin["skill"] for pin in now["body"]["uses"]} == {newer["id"], me.named["folder"]}
    ran = record.trials(me.db, now["id"])
    assert sum(t["kind"] == "sandbox" and t["passed"] for t in ran) >= 16
    assert sum(t["kind"] == "regression" and t["detail"].get("components") == 2 for t in ran) == learn.CASES["history"]
    assert used(me) == now["id"] and worked(me, now) is None


def test_a_newer_composite_that_fails_an_old_ones_case_does_not_take_over(me, monkeypatch):
    whole = me.in_use()
    newer, real = replaced(me, "rename"), trials.check
    monkeypatch.setattr(trials, "check", lambda db, row, case, *a, **kw: real(db, row, dict(case, body=dict(
        case["body"], post=[*case["body"]["post"][:-1], {"p": "file_exists", "path": "never.txt"}])) if any(
            pin["skill"] == newer["id"] for pin in case["body"]["uses"]) else case, *a, **kw))
    assert worked(me, whole) == "keep" and stands(me, whole)[0] == "active"
    assert [r["reason"] for r in record.skills(me.db, lineage=whole["lineage"], state="retired")] == ["regression_failed"]
    assert used(me) is None


@pytest.mark.parametrize("how", ["quarantined", "retired", "rolled_back"])
def test_one_on_an_old_version_of_a_part_that_then_left_use_is_set_aside(me, monkeypatch, how):
    whole = me.in_use()
    newer = replaced(me, "rename")
    with monkeypatch.context() as m:
        fails(m, lambda body: any(pin["skill"] == newer["id"] for pin in body["uses"]))
        assert worked(me, whole) == "keep"                          # it stays on the version it pins
    if how == "rolled_back":
        skills.demote(me.db, newer["id"], me.clock(), reason="live_failure")
        assert stands(me, whole) == ("quarantined", "dependency") and used(me) is None       # at once
        assert worked(me, whole) == "retire" and stands(me, whole) == ("retired", "review")
        return
    else:
        record.move_skill(me.db, newer["id"], "active", "quarantined", "review", me.clock())
        if how == "retired":
            record.move_skill(me.db, newer["id"], "quarantined", "retired", "review", me.clock())
    assert used(me) is None                                         # not even before its review
    assert worked(me, whole) == "quarantine" and stands(me, whole) == ("quarantined", "dependency")
    assert used(me) is None


def test_a_composite_the_owner_put_in_use_is_set_aside_once_a_part_lacks_the_support_its_use_asks_for(me):
    """It would stay in use and never run: `compose.fitting` asks of it what the gate does, whoever promoted it."""
    _word, row = me.tried()
    skills.promote(me.db, row["id"], me.clock(), cfg=kit.CFG)
    assert used(me) == row["id"]
    me.sql("DELETE FROM nervous_trials WHERE skill_id=? AND kind='sandbox'", me.named["folder"])
    assert used(me) is None and worked(me, row, "evidence_changed") == "quarantine"
    assert stands(me, row) == ("quarantined", "review")

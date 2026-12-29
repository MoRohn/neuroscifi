"""What a skill in use must still do when it is reviewed (CONTINUAL, spec 8.4): the set is made from the skill's own
lessons and what was recorded of its use, at the moment of the review, and never from an evaluator's file."""
import ast
from collections import Counter
from pathlib import Path

import pytest

from nervous_typedkit import PAIRS, Person, exists, plan_rename, renaming
from neuroscifi.instance import governance, store
from neuroscifi.nervous import learn, record, skills, trials
from neuroscifi.webcortex import state

SRC = Path(__file__).resolve().parents[2] / "src" / "neuroscifi"
OTHER_WORDS = "Please rename the file {} to {}"


@pytest.fixture
def me(tmp_path):
    person = Person(tmp_path)
    yield person
    person.db.close()


def lessons(count, name="a", said="Rename {} to {}"):
    return [renaming(f"{name}{n}.txt", f"{name}{n}-new.txt", said) for n in range(count)]


def of(me, row):
    return learn.regression_set(me.db, me.skill(row))


def named(cases, kind):
    return [c["episode"] for c in cases if c["kind"] == kind]


def only(cases, kind):
    assert len(named(cases, kind)) == 1
    return next(c for c in cases if c["kind"] == kind)


def note(me, task, kind, detail):
    with store.write(me.db):
        state.log_event(me.db, task, kind, detail, me.clock())


def newest_first(me, ids):
    return sorted(ids, key=lambda e: (-record.episode(me.db, e)["finished_at"], e))


def test_the_newest_lessons_and_the_ones_with_the_rarest_names(me):
    row = me.learn([renaming("odd.md", "even.md"), *lessons(5)])
    drawn = record.skill_sources(me.db, row["id"])
    assert len(drawn) == 6
    cases = of(me, row)
    assert named(cases, "history") == newest_first(me, drawn)[:4]
    assert len(named(cases, "rare")) == 2
    odd = min(drawn, key=lambda e: record.episode(me.db, e)["finished_at"])
    assert named(cases, "rare")[0] == odd                                 # the only .md among them
    assert not set(named(cases, "rare")) & set(named(cases, "history"))
    assert all(c["expect"] == "pass" for c in cases)
    assert of(me, row) == cases                                           # the same each time it is asked


def test_a_task_the_skill_failed_and_the_model_then_did_must_pass(me):
    row = me.learn([renaming(*p) for p in PAIRS])
    done = me.ask(*renaming("late.txt", "later.txt", OTHER_WORDS))
    assert named(of(me, row), "corrected") == []
    note(me, done.task, "stage", {"phase": "reflex", "skill": row["id"], "stopped": "mismatch", "step": 1})
    case = only(of(me, row), "corrected")
    assert (case["episode"], case["expect"]) == (done.episode["id"], "pass")


def test_a_failure_of_the_skill_that_nobody_put_right_is_no_case(me):
    row = me.learn([renaming(*p) for p in PAIRS])
    said, files, plan, turns = plan_rename("late.txt", "later.txt")
    failed = me.ask_plan(said.replace("Rename", "Please rename"), files, dict(plan, goal=[*plan["goal"], exists("never.txt")]), turns)
    assert failed.outcome != "verified" and trials.usable(me.db, row["body"], failed.episode["id"])
    note(me, failed.task, "stage", {"phase": "reflex", "skill": row["id"], "stopped": "mismatch", "step": 1})
    assert named(of(me, row), "corrected") == []


def test_a_request_it_stayed_quiet_on_must_stay_so(me):
    row = me.learn([renaming(*p) for p in PAIRS])
    near = me.ask(*renaming("late.txt", "later.txt", OTHER_WORDS))
    assert near.quiet == [("near_match", row["id"], "words")]
    case = only(of(me, row), "near_match")
    assert (case["episode"], case["expect"]) == (near.episode["id"], "quiet")


def test_what_an_earlier_version_did_not_know_is_not_held_against_the_one_that_learned_it(me):
    first = me.learn([renaming(*p) for p in PAIRS])
    near = me.ask(*renaming("late.txt", "later.txt", OTHER_WORDS))
    taught = me.ask(*renaming("a1.md", "b1.md"))
    assert taught.quiet == [("near_match", first["id"], "shape")]
    assert named(of(me, first), "near_match") == [taught.episode["id"], near.episode["id"]]
    me.sleep("cycle-2")
    (second,) = record.skills(me.db, state="active")
    assert second["version"] == 2 and named(of(me, second), "near_match") == []


def test_a_case_that_must_stay_quiet_fails_when_the_skill_would_take_it(me, monkeypatch):
    row = me.learn([renaming(*p) for p in PAIRS])
    me.ask(*renaming("late.txt", "later.txt", OTHER_WORDS))
    case = only(of(me, row), "near_match")

    def checked(n):
        return trials.check(me.db, me.skill(row), case, "nt_" + str(n) * 32, me.path, me.clock())
    assert checked(1) is True
    monkeypatch.setattr(skills, "_worded", lambda *a: True)
    assert checked(2) is False
    assert me.skill(row)["regressions_failed"] == 1


def test_the_other_skills_of_the_place_are_the_control(me):
    first = me.learn([renaming(*p) for p in PAIRS])
    for ask in lessons(3, "u", OTHER_WORDS):
        assert me.ask(*ask).outcome == "verified"
    assert named(of(me, first), "control") == []
    me.sleep("cycle-2")
    (second,) = [r for r in record.skills(me.db, state="active") if r["id"] != first["id"]]
    case = only(of(me, first), "control")
    assert case["episode"] in record.skill_sources(me.db, second["id"]) and case["digest"] == second["body_digest"]


def test_what_is_built_on_the_skill_is_tried_with_it(me):
    row = me.learn([renaming(*p) for p in PAIRS])
    body = dict(row["body"], uses=[{"skill": row["id"], "lineage": row["lineage"], "version": 1,
                                    "digest": row["body_digest"]}])
    built = record.add_skill(me.db, {
        "lineage": "f" * 16, "version": 1, "environment": "files", "env_class": "e" * 16, "intent_class": "d" * 16,
        "verbs": row["verbs"], "body": body, "body_digest": skills.digest_of(body), "support": 2,
        "origin_device": "home"}, body["sources"], me.clock())
    record.move_skill(me.db, built, "proposed", "eligible", "trials_passed", me.clock())
    assert named(of(me, row), "downstream") == []                                     # (it is not in use yet)
    record.move_skill(me.db, built, "eligible", "active", "owner", me.clock())       # (as an earlier build let them)
    case = only(of(me, row), "downstream")
    assert case["digest"] == skills.digest_of(body) and case["expect"] == "pass"


def test_there_are_at_most_fourteen_cases_and_each_kind_has_its_own_most(me):
    row = me.learn([renaming("odd.md", "even.md"), *lessons(5)])
    for n in range(4):
        near = me.ask(*renaming(f"n{n}.txt", f"m{n}.txt", OTHER_WORDS))
        assert near.outcome == "verified"
        note(me, near.task, "stage", {"phase": "reflex", "skill": row["id"], "stopped": "post", "step": 1})
    kinds = Counter(c["kind"] for c in of(me, row))
    assert kinds == {"history": 4, "rare": 2, "corrected": 2, "near_match": 2}
    assert sum(learn.CASES.values()) == 14 and all(kinds[k] <= most for k, most in learn.CASES.items())


def test_the_set_is_made_when_it_is_asked_for_and_keeps_nothing_that_was_forgotten(me):
    row = me.learn([renaming(*p) for p in PAIRS])
    near = me.ask(*renaming("late.txt", "later.txt", OTHER_WORDS))
    assert near.episode["id"] in named(of(me, row), "near_match")
    governance.forget_research(me.db, near.task, me.clock())
    cases = of(me, row)
    assert cases and near.episode["id"] not in {c["episode"] for c in cases}


# ---- none of it is the evaluator's -----------------------------------------------------------------------------------

REVIEWERS = ("growth/lifecycle.py", "growth/steps.py", "nervous/learn.py", "nervous/trials.py", "nervous/skills.py",
             "nervous/consolidate.py", "nervous/record.py")


def reaches_the_evaluator(source) -> set:
    """What a module imports from, or names a path of, the evaluator's code and cases."""
    out = set()
    for node in ast.walk(ast.parse(source)):
        names = [a.name for a in node.names] if isinstance(node, (ast.Import, ast.ImportFrom)) else []
        if isinstance(node, ast.ImportFrom):
            names.append(node.module or "")
        out |= {n for n in names if {"acceptance", "tests"} & set(n.split("."))}
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and "\n" not in node.value:
            out |= {node.value for part in ("acceptance/", "acceptance.", "tests/", "data/continual") if part in node.value}
        if isinstance(node, ast.Name) and node.id in ("import_module", "__import__", "importlib"):
            out.add(node.id)
    return out


@pytest.mark.parametrize("rel", REVIEWERS)
def test_nothing_that_makes_or_runs_the_set_reaches_the_evaluators_cases(rel):
    assert (SRC / rel).exists(), rel
    assert reaches_the_evaluator((SRC / rel).read_text(encoding="utf-8")) == set()


@pytest.mark.parametrize("planted", [
    "from ..acceptance import continual\n", "from ..acceptance.continual import cases\n",
    "import neuroscifi.acceptance.nervous.tasks\n", "def f():\n    open('tests/data/continual/cases.json')\n",
    "P = root / 'data/continual' / 'a.json'\n", "import importlib\nM = importlib.import_module('x')\n",
])
def test_the_scan_catches_a_planted_reach(planted):
    assert reaches_the_evaluator(planted)

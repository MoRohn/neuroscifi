"""v1 fix lane F1, security review MEDIUM-1: a paired phone not marked as the owner's never reads the owner's knowledge.

The resume card's accepted constraints are accepted knowledge rows of the task's project (the owner's knowledge), and
the "which project" question quotes the disagreeing statements. A Pocket family that is not the owner's own (submit
without `follows`, resume.answer with a family) gets neither: the card's constraints are withheld (named in
`uncertain`, never an empty "none" that would claim there are no constraints) and the question is not asked at all
(v1 F3: it would say that knowledge differs by project). The owner's surfaces (no family) are unchanged: the control."""
import json

import pytest
import test_projects_resume as k3

from neuroscifi.webcortex import orchestrator, projects, resume

FAMILY = "f" * 64
T0 = k3.T0
individual = k3.individual


@pytest.fixture
def two_projects(individual):
    db, path = individual
    k3.produced(db, k3.DEADLINE["atlas"], "atlas", T0 - 900, 1)
    k3.produced(db, k3.DEADLINE["atlas2"], "atlas2", T0 - 800, 2)
    return db


def statements_in(out) -> list:
    said = json.dumps(out)
    return [s for s in k3.DEADLINE.values() if s in said]


def test_f1_a_family_not_the_owners_gets_the_which_project_question_without_knowledge(two_projects):
    """v1 F3: not even the question without its statements (it said that knowledge differs by project): the request
    goes on with no project (tests/webcortex/test_v1_f3_family_what_changed.py)."""
    db = two_projects
    out = orchestrator.submit(db, k3.ASK, T0, origin="pocket", family=FAMILY,
                              surface=projects.surface_of("pocket", FAMILY))
    assert out.get("kind") != "which_project" and "id" in out and out.get("project") is None
    assert statements_in(out) == []
    owner = orchestrator.submit(db, k3.ASK, T0, surface="console")                       # control: the owner
    assert statements_in(owner) and set(owner["projects"]) == {"atlas", "atlas2"}
    followed = orchestrator.submit(db, k3.ASK, T0, origin="pocket", family=FAMILY, follows=True,
                                   surface=projects.surface_of("pocket", FAMILY))       # the owner's own phone
    assert statements_in(followed) and len(followed["knowledge_ids"]) == 2


def test_f1_a_family_not_the_owners_gets_a_resume_card_without_accepted_knowledge(two_projects):
    db = two_projects
    surface = projects.surface_of("pocket", FAMILY)
    mine = orchestrator.submit(db, f"for project atlas: {k3.ASK}", T0, origin="pocket", family=FAMILY, surface=surface)
    assert mine["project"] == "atlas"
    out = orchestrator.submit(db, "Pick up where we stopped", T0 + 1, origin="pocket", family=FAMILY,
                              surface=surface, resume=True)
    assert out["kind"] == "resume" and out["task_id"] == mine["id"]
    assert statements_in(out) == [] and out["card"]["accepted_constraints"] == []
    assert "accepted_constraints" in out["card"]["uncertain"]
    assert out["card"]["goal"]["objective"] == k3.ASK                         # its own task's card is still there
    direct = resume.answer(db, "resume", T0 + 1, family=FAMILY, task_id=mine["id"])     # Pocket's research_resume
    assert statements_in(direct) == [] and direct["card"]["accepted_constraints"] == []
    owner = resume.answer(db, "resume", T0 + 1, task_id=mine["id"])                       # control: the owner
    assert statements_in(owner) == [k3.DEADLINE["atlas"]] and "accepted_constraints" not in owner["card"]["uncertain"]

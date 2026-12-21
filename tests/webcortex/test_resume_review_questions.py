"""V1 K4 (spec 5.4: unresolved work first, then recency), found by the combined acceptance journey (lane k4): an
offer to review what a finished research found ("Accept as knowledge: ...?", or the aggregate "N candidates await
review") is the knowledge's question, not work of the task left open, so it does not keep a finished task ahead of the
owner's later work. A question the task itself asked to go on (which place, an approval) still does."""
import pytest

from neuroscifi.instance import store
from neuroscifi.nervous import grants
from neuroscifi.webcortex import knowledge, orchestrator, resume
from test_orchestrator import T0, open_individual


@pytest.fixture
def resume_individual(tmp_path):
    """The completed file counts in the resume history must be eligible local actions."""
    folder = tmp_path / "fruit"
    folder.mkdir()
    (folder / "fruit.txt").write_text("fig\nplum\n")
    for db, path in open_individual(tmp_path):
        grants.grant(db, {"environment": "files", "scope_value": str(folder), "risk_max": "observe"},
                     T0, by="owner_cli")
        yield db, path


def _finished(db, objective, at):
    task = orchestrator.submit(db, objective, at, surface="console", origin="console")
    if "fruit.txt" in objective:
        assert task["mode"] == "act"
    with store.write(db):
        db.execute("UPDATE web_tasks SET status='completed', finished_at=?, updated_at=? WHERE id=?",
                   (at + 1, at + 1, task["id"]))
    return task["id"]


@pytest.mark.parametrize("scope", ["knowledge", "review"])
def test_a_review_offer_does_not_keep_a_finished_research_ahead_of_later_work(resume_individual, scope):
    db, _ = resume_individual
    earlier = _finished(db, "for project Atlas: When is the Atlas report deadline?", T0)
    with store.write(db):
        item = db.execute("INSERT INTO web_knowledge(key,version,statement,status,confidence,uncertainty,"
                          "freshness_class,first_verified_at,last_verified_at,valid_from,supporting,contradicting,"
                          "sources,claim_values,polarity,task_id,created_at,updated_at) VALUES('atla deadlin',1,"
                          "'The Atlas report deadline is 14 March 2027.','provisional',0.7,0.1,'stable',?,?,?,'[]',"
                          "'[]','[]','[]',1,?,?,?)", (T0, T0, T0, earlier, T0, T0)).lastrowid
        knowledge.open_question(db, f"web:knowledge:{item}" if scope == "knowledge" else f"web:review:{earlier}",
                                "Accept as knowledge: «The Atlas report deadline is 14 March 2027.»?", T0 + 2)
    later = _finished(db, "Count the lines that contain fig in fruit.txt", T0 + 10)
    out = orchestrator.submit(db, "Pick up where we stopped", T0 + 20, surface="console", origin="console",
                              resume=True)
    assert out["kind"] == "resume" and out["task_id"] == later
    assert out["card"]["goal"]["project"] == "atlas"            # the later work was asked in the active project
    shown = resume.card(db, earlier, T0 + 20)                    # the offer is still on the earlier task's card
    assert [q["scope"] for q in shown["open_questions"]] == [f"web:knowledge:{item}" if scope == "knowledge"
                                                             else f"web:review:{earlier}"]


def test_a_question_the_task_asked_to_go_on_still_comes_first(resume_individual):
    db, _ = resume_individual
    earlier = _finished(db, "for project Atlas: Count the lines that contain fig in fruit.txt or notes.txt", T0)
    with store.write(db):                                        # control: the task's own question (which place)
        knowledge.open_question(db, f"web:action:{earlier}", "Which place do you mean: shop or ledger?", T0 + 2)
    _finished(db, "Count the lines that contain plum in fruit.txt", T0 + 10)
    out = orchestrator.submit(db, "Pick up where we stopped", T0 + 20, surface="console", origin="console",
                              resume=True)
    assert out["kind"] == "resume" and out["task_id"] == earlier

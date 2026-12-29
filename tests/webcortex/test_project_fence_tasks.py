"""The project fence around tasks (test_project_fence.py holds the candidates and the names): a task made from a
project's task or item carries the project, so what it finds stays there, and a task nobody asked for whose subject a
project holds is closed when it is claimed, also when it was queued before the fence. What the owner starts runs."""
import json

import pytest

from neuroscifi import background
from neuroscifi.instance import store
from neuroscifi.instance.errors import ValidationError
from neuroscifi.webcortex import (autonomy, claims, curiosity, knowledge, orchestrator, predictions, projects,
                                  scheduler, state)
from test_orchestrator import QUESTION, T0, build, open_individual, serve
from test_project_fence import DAY, PROJECT, TAGGED, finished, hypothesis, item, tag

PHONE = "pocket:" + "0f" * 8
ZEPHYR = "The latest version of the Zephyr compiler supports three boards."      # looking it up finds another fact


@pytest.fixture
def individual(tmp_path):
    yield from open_individual(tmp_path)


@pytest.fixture
def db(individual):
    db, _ = individual
    autonomy.enable(db, T0 - DAY)
    return db


@pytest.fixture
def services(individual, db, web):
    services = build(db, individual[1], serve(web))
    yield services
    services.close()


def queued(db, objective, origin, record=None):
    """A task as it was queued before the fence: inserted without prepare's refusal, its decision event as its
    launcher wrote it."""
    prepared = orchestrator.prepare(db, objective, T0, mode="fact_verification", origin="console") | {"origin": origin}
    prepared.pop("project", None)
    with store.write(db):
        task = orchestrator.insert(db, prepared, T0)
        if record is not None:
            state.log_event(db, task, "decision", record, T0)
    return task


def untagged(db):
    return [r for r in db.execute("SELECT id, statement FROM web_knowledge WHERE CAST(id AS TEXT) NOT IN (SELECT ref "
                                  "FROM web_projects WHERE kind='knowledge')")]


def closed(db, task):
    """Cancelled with the fence's reason, nothing sent, nothing that names the project, never started again."""
    row = state.task(db, task)
    kinds = [k for (k,) in db.execute("SELECT kind FROM web_events WHERE task_id=?", (task,))]
    return (row["status"], row["error"], row["lease_holder"]) == ("cancelled", projects.ITEM, None) and \
        "query" not in kinds and scheduler.claim_next(db, "again", T0 + DAY) is None


# ---- 1: queued again -------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("project", [PROJECT, None])
def test_what_a_requeued_project_task_finds_stays_in_the_project(db, services, project):
    first = finished(db, QUESTION, project)
    with store.write(db):
        state.update_task(db, first, T0, status="partial")
    child = orchestrator.requeue(db, first, T0, origin="console")
    assert child["requeued"] == "child" and child.get("project") == project
    orchestrator.run(db, child["id"], services)
    assert db.execute("SELECT count(*) FROM web_knowledge").fetchone()[0] > 0
    assert (untagged(db) == []) is (project is not None)


@pytest.mark.parametrize("record", ["knowledge", "hypothesis"])
def test_a_closed_autonomous_task_the_owner_queues_again_runs_in_the_project(db, services, record):
    kid = item(db, TAGGED, PROJECT)
    ref = {"knowledge_id": kid} if record == "knowledge" else {
        "hypothesis_id": hypothesis(db, finished(db, "How large is the Ostra basin?", PROJECT))}
    task = queued(db, "Ostra basin lowland area", "curiosity", {"autonomy": {"key": "k", **ref}})
    orchestrator.run(db, task, services)
    assert closed(db, task)
    child = orchestrator.requeue(db, task, T0, origin="console")
    assert child["project"] == PROJECT
    assert orchestrator.run(db, child["id"], services)["error"] != projects.ITEM


# ---- 2: the owner's refresh ------------------------------------------------------------------------------------------

@pytest.mark.parametrize("project", [PROJECT, None])
def test_what_the_owners_refresh_of_a_project_item_finds_stays_in_the_project(db, services, project):
    kid = item(db, ZEPHYR, project)
    task = knowledge.refresh(db, kid, T0, origin="console")
    assert task.get("project") == project
    orchestrator.run(db, task["id"], services)
    assert db.execute("SELECT count(*) FROM web_knowledge").fetchone()[0] > 1
    assert (untagged(db) == []) is (project is not None)
    if project:
        assert autonomy.admission(db, T0 + 90 * DAY, path="idle", limit=50)["chosen"] == []


def test_an_owners_refresh_queued_before_the_fence_takes_the_project_when_it_is_claimed(db, services):
    kid = item(db, ZEPHYR, PROJECT)
    task = queued(db, ZEPHYR, f"refresh-owner:{kid}")
    done = orchestrator.run(db, task, services)
    assert done["error"] is None and done["project"] == PROJECT and untagged(db) == []
    assert db.execute("SELECT count(*) FROM web_knowledge").fetchone()[0] > 1


# ---- 3: monitors -----------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("project", [PROJECT, None])
def test_the_owners_monitor_of_a_project_items_words_keeps_what_it_finds_in_the_project(db, services, project):
    item(db, ZEPHYR, project)
    state.set_config(db, {"autonomous": False}, T0)
    mon = scheduler.monitor_add(db, ZEPHYR, T0, interval=7200, authorized_by="owner")
    report = scheduler.tick(db, T0, services)
    assert [r["origin"] for r in report["ran"]] == [f"monitor:{mon['id']}"]
    assert state.task(db, report["ran"][0]["task_id"])["project"] == project
    assert db.execute("SELECT count(*) FROM web_knowledge").fetchone()[0] > 1
    assert (untagged(db) == []) is (project is not None)


@pytest.mark.parametrize("project", [PROJECT, None])
def test_a_devices_monitor_of_a_project_items_words_does_not_run(db, project):
    item(db, TAGGED, project)
    mon = scheduler.monitor_add(db, TAGGED, T0, interval=7200, authorized_by=PHONE)
    with store.write(db):
        knowledge.apply_review(db, {"id": mon["pending_id"], "scope": f"web:monitor:{mon['id']}"}, True, T0)
    state.set_config(db, {"autonomous": False}, T0)
    report = scheduler.tick(db, T0, None, queue=True)
    refused = [s["reason"] for s in report["skipped"] if s.get("monitor_id") == mon["id"]]
    assert refused == ([projects.ITEM] if project else [])
    assert len(report["queued"]) == (0 if project else 1)


def test_a_monitor_of_words_a_standing_item_also_has_is_no_projects(db):
    item(db, TAGGED, PROJECT)
    with store.write(db):
        db.execute("INSERT INTO web_knowledge(key,version,statement,status,confidence,uncertainty,freshness_class,"
                   "first_verified_at,last_verified_at,created_at,updated_at) SELECT key,2,statement,status,confidence,"
                   "uncertainty,freshness_class,first_verified_at,last_verified_at,created_at,updated_at FROM "
                   "web_knowledge")
    mon = scheduler.monitor_add(db, TAGGED, T0, interval=7200, authorized_by="owner")
    scheduler.tick(db, T0, None, queue=True)
    task = db.execute("SELECT id FROM web_tasks WHERE origin=?", (f"monitor:{mon['id']}",)).fetchone()[0]
    assert state.task(db, task)["project"] is None


# ---- 4: queued before the fence --------------------------------------------------------------------------------------

def before(db, how, project):
    """One autonomous task queued before the fence, for each way its subject is recorded."""
    kid, key = item(db, TAGGED, project), claims.claim_key(TAGGED)
    if how == "a refresh":
        return queued(db, TAGGED, f"refresh:{kid}")
    if how == "a monitor":
        mon = scheduler.monitor_add(db, TAGGED, T0, interval=7200, authorized_by=PHONE)
        return queued(db, TAGGED, f"monitor:{mon['id']}")
    if how == "a hypothesis":
        hid = hypothesis(db, finished(db, "How large is the Ostra basin?", project))
        return queued(db, "Ostra basin lowland area", "curiosity", {"autonomy": {"key": key, "hypothesis_id": hid}})
    record = {"an item": {"autonomy": {"key": key, "knowledge_id": kid}},
              "the legacy rule": {"autonomy": "admitted by the legacy tick rule", "key": key},
              "a gap": {"autonomy": {"key": "ostra lowland gap"}}, "no record": None}[how]
    if how == "a gap":
        task = finished(db, "How large is the Ostra basin?", project)
        with store.write(db):
            db.execute("INSERT INTO web_feedback(key,task_id,effect,created_at) VALUES('ostra lowland gap',?,"
                       "'unchanged',?)", (task, T0 - DAY))
        return queued(db, "Ostra lowland gap", "curiosity", record)
    return queued(db, TAGGED, "curiosity", record)


HOW = ["a refresh", "a monitor", "a hypothesis", "an item", "the legacy rule", "a gap", "no record"]


@pytest.mark.parametrize("how", HOW)
def test_an_autonomous_task_already_queued_for_a_projects_subject_is_closed_when_claimed(db, services, how):
    task = before(db, how, PROJECT)
    assert scheduler.claim_next(db, services.holder, T0) == (task, False)
    orchestrator.run(db, task, services)
    assert closed(db, task)
    events = json.dumps(list(db.execute("SELECT detail FROM web_events WHERE task_id=? AND kind='cancelled'", (task,))))
    assert projects.ITEM in events and PROJECT not in events and "Ostra" not in events


@pytest.mark.parametrize("how", HOW)
def test_the_same_task_without_a_project_runs(db, services, how):
    task = before(db, how, None)
    assert orchestrator.run(db, task, services)["error"] != projects.ITEM
    assert db.execute("SELECT count(*) FROM web_events WHERE task_id=? AND kind='started'", (task,)).fetchone()[0] == 1


def test_an_interrupted_one_is_closed_too(db, services):
    task = before(db, "an item", PROJECT)
    with store.write(db):
        state.update_task(db, task, T0, status="discovering", stage="discovering")
    orchestrator.resume(db, task, services)
    assert closed(db, task)


def test_the_prediction_of_a_closed_refresh_queues_nothing_more(db, services):
    kid = item(db, TAGGED, PROJECT)
    pid = predictions.add(db, kid, "it will still hold", T0 - 10, T0 - DAY)
    task = queued(db, TAGGED, f"refresh:{kid}")
    with store.write(db):
        db.execute("UPDATE web_predictions SET task_id=? WHERE id=?", (task, pid))
    orchestrator.run(db, task, services)
    for at in (T0 + 60, T0 + 2 * DAY):
        scheduler.tick(db, at, None, queue=True)
    assert [t for (t,) in db.execute("SELECT id FROM web_tasks")] == [task] and closed(db, task)


@pytest.mark.parametrize("asked", ["resumed", "failed and queued again", "a proposal the owner confirmed"])
def test_an_autonomous_task_the_owner_started_is_not_refused(db, services, asked):
    task = before(db, "an item", PROJECT)
    with store.write(db):
        if asked == "resumed":
            background.asked_by_owner(db, task, "curiosity", T0)
        elif asked == "failed and queued again":
            state.update_task(db, task, T0, status="failed", finished_at=T0)
        else:
            state.update_task(db, task, T0, stage="proposed")
    if asked == "failed and queued again":
        assert orchestrator.requeue(db, task, T0, origin="console")["requeued"] == "same"
    elif asked.startswith("a proposal"):
        with store.write(db):
            knowledge.apply_review(db, {"id": 1, "scope": f"web:research:{task}"}, True, T0)
    done = orchestrator.run(db, task, services)
    assert done["error"] is None and done["project"] == PROJECT


def test_a_standing_choice_does_not_start_a_proposal_for_a_project(db, services):
    """The proposal was made before the item was given to the project; "skip these questions" is not the owner asking."""
    kid = item(db, TAGGED)
    task = curiosity.propose(db, next(c for c in curiosity.rank(db, T0) if not c["excluded"]), T0)["id"]
    tag(db, "knowledge", kid, PROJECT)
    with store.write(db):
        knowledge.apply_review(db, {"id": 1, "scope": f"web:research:{task}"}, True, T0, standing=True)
    orchestrator.run(db, task, services)
    assert closed(db, task)


def test_a_clients_task_with_a_projects_words_is_refused_below_its_tools_too(db):
    item(db, TAGGED, PROJECT)
    with pytest.raises(ValidationError, match="project_item"):
        orchestrator.submit(db, TAGGED, T0, mode="fact_verification", origin="mcp")


@pytest.mark.parametrize("origin", ["console", "cli", "voice", "pocket"])
def test_what_the_owner_asks_is_never_refused(db, services, origin):
    item(db, TAGGED, PROJECT)
    task = orchestrator.submit(db, TAGGED, T0, mode="fact_verification", origin=origin)["id"]
    assert orchestrator.run(db, task, services)["error"] is None

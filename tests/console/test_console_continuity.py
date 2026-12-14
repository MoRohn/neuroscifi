"""The console's continuation on load or return (V1 P-b, spec 5.4): GET /api/web/resume is the resume resolver's
answer for the console's active project (webcortex/resume.py answer), read without writing anything: the line offers
one continuation from it, and the owner's choice among a "which_task" question's candidates is ?task=<id>. Expected
values are written from the spec: unresolved work first, two or more of it one question, the owner's own tasks only
(never an autonomous one), nothing remembered for follow-ups by merely offering."""
import pytest

from neuroscifi.instance import store
from neuroscifi.webcortex import orchestrator, projects
from test_console_web import MISSING, T0, enable, idle, instance, web  # noqa: F401 - fixtures


def rows(c, sql, *args):
    db = store.open_existing(c.path)
    try:
        return db.execute(sql, args).fetchall()
    finally:
        db.close()


def asked(c, objective, **extra):
    return c.ok("POST", "/api/web/tasks", {"objective": objective, **extra})


def test_with_no_earlier_work_the_line_has_nothing_to_offer(idle):  # noqa: F811
    out = idle.ok("GET", "/api/web/resume")
    assert out == {"kind": "resume", "project": None, "task_id": None, "card": None, "active_project": None,
                   "said": "There is no earlier work of yours to pick up."}


def test_one_open_task_is_the_one_continuation_with_its_card_and_nothing_is_written(idle):  # noqa: F811
    enable(idle)
    task = asked(idle, "What is the latest Kestrel release?")
    before = rows(idle, "SELECT surface, project, task_id FROM web_surfaces")
    events = rows(idle, "SELECT count(*) FROM web_events")
    out = idle.ok("GET", "/api/web/resume")
    assert out["kind"] == "resume" and out["task_id"] == task["id"]
    assert out["card"]["goal"]["objective"] == "What is the latest Kestrel release?"
    assert out["card"]["goal"]["status"] == "queued"
    assert out["card"]["next_step"] == {"step": "wait", "detail": "queued for the worker", "recoverable": True}
    assert rows(idle, "SELECT surface, project, task_id FROM web_surfaces") == before     # offered, not remembered
    assert rows(idle, "SELECT count(*) FROM web_events") == events
    assert rows(idle, "SELECT count(*) FROM web_tasks") == [(1,)]                          # nothing queued


def test_two_open_tasks_are_one_question_and_the_owner_chooses_one(idle):  # noqa: F811
    enable(idle)
    first = asked(idle, "What is the latest Kestrel release?")
    second = asked(idle, "What is the latest Heron release?")
    out = idle.ok("GET", "/api/web/resume")
    assert out["kind"] == "which_task"
    assert {t["id"] for t in out["candidates"]} == {first["id"], second["id"]}
    assert out["question"].startswith("More than one piece of work is open:")
    chosen = idle.ok("GET", f"/api/web/resume?task={first['id']}")
    assert chosen["kind"] == "resume" and chosen["task_id"] == first["id"]
    assert chosen["card"]["goal"]["objective"] == "What is the latest Kestrel release?"
    # a task that is not one of the owner's to pick up: unknown, or started by the individual itself
    assert idle.get(f"/api/web/resume?task={MISSING}")[0] == 404
    db = store.open_existing(idle.path)
    auto = orchestrator.submit(db, "What is the latest Osprey release?", T0, origin="curiosity")
    db.close()
    assert idle.get(f"/api/web/resume?task={auto['id']}")[0] == 404
    assert idle.get("/api/web/resume?task=not-a-uuid")[0] == 400
    assert idle.get("/api/web/resume?other=1")[0] == 400


def test_the_active_project_is_said_and_scopes_the_offer(idle):  # noqa: F811
    enable(idle)
    asked(idle, "What is the latest Kestrel release?")                                  # standing, no project
    inside = asked(idle, "for project Atlas: What is the latest Heron release?")
    assert inside["active_project"] == "atlas"         # projects.name: lower case
    out = idle.ok("GET", "/api/web/resume")
    assert out["active_project"] == "atlas" and out["project"] == "atlas"
    assert out["task_id"] == inside["id"]                       # only the project's own task is a candidate
    asked(idle, "no project")
    assert idle.ok("GET", "/api/web/resume")["active_project"] is None
    db = store.open_existing(idle.path)
    assert projects.surface(db, "console")["project"] is None
    db.close()


# ---- the preview form's record (V1 P-d): n2's kept preview, read without writing; a stale one says what changed ----

def test_the_kept_preview_of_writing_an_artifact_is_read_with_what_changed_since(idle, tmp_path):  # noqa: F811
    from neuroscifi.artifacts import produce, revise

    work = tmp_path / "work"
    work.mkdir()
    (work / "sales.csv").write_bytes(b"month,sales\njan,10\nfeb,12\n")
    db = store.open_existing(idle.path)
    try:
        made = produce.produce(db, "a table of the sales by month",
                               [produce.Given("sales.csv", (work / "sales.csv").read_bytes())], form="table", now=T0 + 1)
        assert made.status == "made", made.words
        aid = made.artifact
    finally:
        db.close()
    assert idle.ok("GET", f"/api/artifacts/{aid}/preview") == {"preview": None}     # none kept
    db = store.open_existing(idle.path)
    try:
        shown = revise.preview(db, aid, work / "report.html", [work / "sales.csv"], now=T0 + 2)
        sides = rows(idle, "SELECT count(*) FROM artifacts")
    finally:
        db.close()
    out = idle.ok("GET", f"/api/artifacts/{aid}/preview")["preview"]
    assert {k: out[k] for k in shown} == shown and out["changed"] == []    # as kept; nothing changed since
    assert rows(idle, "SELECT count(*) FROM artifacts") == sides            # read, never written
    (work / "sales.csv").write_bytes(b"month,sales\njan,10\nfeb,13\n")    # the input changed: the preview is stale
    out = idle.ok("GET", f"/api/artifacts/{aid}/preview")["preview"]
    assert out["changed"] == [str(work / "sales.csv")]
    (work / "report.html").write_text("mine\n")                           # and the destination appeared
    assert idle.ok("GET", f"/api/artifacts/{aid}/preview")["preview"]["changed"] == [str(work / "sales.csv"), str(work / "report.html")]
    status, _ = idle.get("/api/artifacts/artifact-" + "0" * 32 + "/preview")
    assert status == 404                                                    # no such artifact
    status, _ = idle.get(f"/api/artifacts/{aid}/preview?x=1")
    assert status == 400


# ---- discard (V1 P-d): an interrupted research is discarded through the forget the owner already has ----------------

def test_a_stopped_research_is_discarded_by_forgetting_it_and_nothing_starts(idle):  # noqa: F811
    """spec 5.5 P-d: "on interrupt the line states what was kept and offers continue / discard". Discard is the owner's
    forget of that research (governance.forget_research: the task with what it kept); nothing is queued or restarted."""
    enable(idle)
    stopped = asked(idle, "What is the latest Kestrel release?")
    other = asked(idle, "What is the latest Heron release?")
    assert idle.ok("POST", f"/api/web/tasks/{stopped['id']}/cancel", {})["status"] == "cancelled"
    out = idle.ok("POST", f"/api/web/tasks/{stopped['id']}/discard", {})
    assert out["status"] == "forgotten"
    assert idle.get(f"/api/web/tasks/{stopped['id']}")[0] == 404
    assert rows(idle, "SELECT id, status FROM web_tasks") == [(other["id"], "queued")]   # the other one untouched
    assert rows(idle, "SELECT count(*) FROM deletion_log WHERE target_kind='research' AND target_id=?", stopped["id"]) == [(1,)]


def test_only_a_stopped_research_can_be_discarded(idle):  # noqa: F811
    enable(idle)
    running = asked(idle, "What is the latest Kestrel release?")
    status, out = idle.post(f"/api/web/tasks/{running['id']}/discard", {})
    assert status == 409 and "stopped" in out["error"]                     # cancel it first: it is not stopped
    db = store.open_existing(idle.path)
    try:
        from neuroscifi.webcortex import state as wstate
        with store.write(db):
            wstate.update_task(db, running["id"], T0 + 20, status="completed", stage=None, finished_at=T0 + 20)
    finally:
        db.close()
    assert idle.post(f"/api/web/tasks/{running['id']}/discard", {})[0] == 409    # a finished one: forget it as such
    assert idle.post(f"/api/web/tasks/{MISSING}/discard", {})[0] == 404
    assert idle.post(f"/api/web/tasks/{running['id']}/discard", {"x": 1})[0] == 400
    assert rows(idle, "SELECT count(*) FROM web_tasks") == [(1,)]


@pytest.mark.parametrize("status", ["partial", "failed"])
def test_a_finished_report_with_gaps_is_not_discarded_a_failed_research_is(idle, status):  # noqa: F811
    """Lane f2 (code review LOW): `partial` is a report the research finished with gaps (budget spent, a stage lost):
    forgetting it is the owner's forget of a research (nsf forget research), not the interrupt line's Discard. A
    failed research is discarded as a cancelled one is (control)."""
    enable(idle)
    task = asked(idle, "What is the latest Kestrel release?")
    db = store.open_existing(idle.path)
    try:
        from neuroscifi.webcortex import state as wstate
        with store.write(db):
            wstate.update_task(db, task["id"], T0 + 20, status=status, stage=None, finished_at=T0 + 20)
    finally:
        db.close()
    status_code, out = idle.post(f"/api/web/tasks/{task['id']}/discard", {})
    if status == "partial":
        assert status_code == 409 and "partial" not in out["error"] and "finished with gaps" in out["error"]
        assert rows(idle, "SELECT count(*) FROM web_tasks WHERE id=?", task["id"]) == [(1,)]
    else:
        assert status_code == 200 and out["status"] == "forgotten"
        assert idle.get(f"/api/web/tasks/{task['id']}")[0] == 404

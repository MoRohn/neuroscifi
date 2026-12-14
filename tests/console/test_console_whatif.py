"""The calculation on a page (V1 K11, P-d; spec 5.5): a task whose calculation the owner kept (`nsf web whatif TASK
... --keep`, an imagined simulation: quarantined, never evidence) carries it in GET /api/web/tasks/<id>, and
POST /api/web/tasks/<id>/whatif asks again with the values the owner edited in the form. The figures still come only
from the task's own knowledge items (whatif.py); an edited value rests on no record; a re-ask is computed on a copy and
writes nothing, unless the owner keeps it, which stores one more imagined record and nothing else. Expected values are
worked by hand from the dates in the statements: shipped 4 January 2027, 9 days in transit, due 14 January 2027."""
from contextlib import closing

from neuroscifi.instance import store
from neuroscifi.webcortex import knowledge, orchestrator, whatif
from test_console_web import MISSING, T0, enable, idle, instance, web  # noqa: F401 - fixtures

ATLAS = ("The Atlas report ships on 4 January 2027.", "The Atlas courier needs 9 days.",
         "The Atlas report deadline is 14 January 2027.")


def atlas(c):
    """A task that used the three items, and the owner's kept calculation with 12 days in transit."""
    enable(c)
    with closing(store.open_existing(c.path)) as db:
        task = orchestrator.submit(db, "Will the Atlas report arrive before its deadline?", T0, origin="console")
        ids = [knowledge.assert_fact(db, s, T0 + n)["id"] for n, s in enumerate(ATLAS)]
        with store.write(db):
            db.executemany("INSERT INTO web_task_premises(task_id, knowledge_id, relation) VALUES(?,?,'used')",
                           [(task["id"], i) for i in ids])
        whatif.calculate(db, task["id"], figures={"ships": f"k:{ids[0]}", "transit": f"k:{ids[1]}",
                                                  "deadline": f"k:{ids[2]}"},
                         result="ships + transit", holds="<= deadline", change={"transit": "12 days"},
                         keep=True, now=T0 + 5)
    return task["id"], ids


def written(c):
    with closing(store.open_existing(c.path)) as db:
        return db.execute("SELECT (SELECT count(*) FROM web_knowledge), (SELECT count(*) FROM imagined), "
                          "(SELECT count(*) FROM web_tasks), (SELECT count(*) FROM pending)").fetchone(), \
            store.state_version(db)


def form(ships="2027-01-04", transit="12", deadline="2027-01-14"):
    """What the page's form sends: every assumption with its value (answer-frame.mjs drawCalculation's recalc)."""
    return [{"name": "ships", "value": ships, "unit": ""}, {"name": "transit", "value": transit, "unit": "days"},
            {"name": "deadline", "value": deadline, "unit": ""}]


def test_the_task_carries_the_calculation_the_owner_kept(idle):  # noqa: F811
    task, ids = atlas(idle)
    calc = idle.ok("GET", f"/api/web/tasks/{task}")["calculation"]
    assert calc["task_id"] == task
    assert calc["result"] == {"value": "2027-01-16", "unit": "date"}            # 4 January + 12 days
    assert calc["flips"] is True                                               # it held with 9 days
    assert calc["threshold"] == {"name": "transit", "value": "10", "unit": "days"}
    assert {a["name"]: (a["value"], a["records"]) for a in calc["assumptions"]} == {
        "ships": ("2027-01-04", [ids[0]]), "transit": ("12", []), "deadline": ("2027-01-14", [ids[2]])}


def test_asking_again_with_one_edited_value_recomputes_and_writes_nothing(idle):  # noqa: F811
    task, ids = atlas(idle)
    before = written(idle)
    out = idle.ok("POST", f"/api/web/tasks/{task}/whatif", {"assumptions": form(transit="10")})
    calc = out["calculation"]
    assert calc["result"] == {"value": "2027-01-14", "unit": "date"}            # 4 January + 10 days: on the day
    assert calc["flips"] is False                                              # held with 9 days, holds with 10
    assert calc["conclusion"].startswith("ships + transit <= deadline holds")
    assert calc["threshold"] == {"name": "transit", "value": "10", "unit": "days"}
    assert {a["name"]: a["records"] for a in calc["assumptions"]} == {"ships": [ids[0]], "transit": [],
                                                                      "deadline": [ids[2]]}
    assert out["kept"] is None and written(idle) == before                     # a read: nothing was written
    # another edited value: the deadline two days earlier, with the recorded 9 days in transit
    calc = idle.ok("POST", f"/api/web/tasks/{task}/whatif",
                   {"assumptions": form(transit="9", deadline="2027-01-12")})["calculation"]
    assert calc["result"] == {"value": "2027-01-13", "unit": "date"} and calc["flips"] is True
    assert calc["threshold"] == {"name": "deadline", "value": "2027-01-13", "unit": "date"}
    assert {a["name"]: a["records"] for a in calc["assumptions"]}["transit"] == [ids[1]]   # unchanged: its record
    assert written(idle) == before


def test_the_recorded_values_ask_again_for_the_recorded_answer(idle):  # noqa: F811
    """Control: the form sent back with the records' own values is the calculation of the records, unchanged."""
    task, ids = atlas(idle)
    calc = idle.ok("POST", f"/api/web/tasks/{task}/whatif", {"assumptions": form(transit="9")})["calculation"]
    assert calc["result"] == {"value": "2027-01-13", "unit": "date"} and calc["flips"] is False
    assert calc["uncertain"] == [] and all(a["records"] for a in calc["assumptions"])
    assert calc["threshold"] is None                  # nothing was changed, so no figure is varied


def test_keeping_a_re_ask_stores_one_imagined_record_and_the_task_carries_it(idle):  # noqa: F811
    task, _ = atlas(idle)
    (knowledge_rows, imagined_rows, tasks, pending), _ = written(idle)
    out = idle.ok("POST", f"/api/web/tasks/{task}/whatif", {"assumptions": form(transit="10"), "keep": True})
    assert out["kept"].startswith("imagined:")
    assert written(idle)[0] == (knowledge_rows, imagined_rows + 1, tasks, pending)   # no knowledge, task or question
    assert idle.ok("GET", f"/api/web/tasks/{task}")["calculation"]["result"]["value"] == "2027-01-14"


def test_what_cannot_be_asked_again_is_refused(idle):  # noqa: F811
    task, _ = atlas(idle)
    with closing(store.open_existing(idle.path)) as db:
        plain = orchestrator.submit(db, "Will the Borealis report arrive in time?", T0, origin="console")["id"]
    assert "calculation" not in idle.ok("GET", f"/api/web/tasks/{plain}")        # nothing kept: no form
    assert idle.post(f"/api/web/tasks/{plain}/whatif", {"assumptions": form()})[0] == 404
    assert idle.post(f"/api/web/tasks/{MISSING}/whatif", {"assumptions": form()})[0] == 404
    before = written(idle)
    for body in ({"assumptions": form(transit="12 kg")},                          # a mass for a time
                 {"assumptions": [{"name": "customs", "value": "2", "unit": "days"}]},   # not a figure of it
                 {"assumptions": "transit=10"}, {"assumptions": form(), "keep": "yes"}, {"assumptions": form(),
                                                                                         "other": 1}):
        assert idle.post(f"/api/web/tasks/{task}/whatif", body)[0] == 400, body
    assert written(idle) == before

"""The console and the owner's standing choices about approvals (owner's request of 2026-12-14, instance/approvals.py):
GET /api/approvals lists every type with its state; POST /api/approvals saves the owner's choice (surface
"console"); an open question of a type carries the option, and answering with it saves the choice and confirms; the
next question of the type is answered as approved and marked; turning it back on asks again from the next time. A
monitor a phone proposes carries no option (v1 fix lane f4: a standing choice answers only for the owner's own work)."""
from contextlib import closing

from neuroscifi.instance import approvals, store
from neuroscifi.webcortex import knowledge, scheduler
from test_console_web import T0, start_console, stop_console

PHONE = "pocket:" + "ab" * 8
METRIC, IMPERIAL = "Reports for project Atlas use metric units", "Project Atlas reports use imperial units"
NAUTICAL = "Reports for project Atlas use nautical units"


def test_the_owner_lists_skips_and_asks_again_from_the_console(tmp_path):
    path = tmp_path / "individual.sqlite"
    store.create(path, T0).close()
    c = start_console(path, None, worker=False)
    try:
        listed = c.ok("GET", "/api/approvals")
        assert [r["type"] for r in listed["approvals"]] == list(approvals.TYPES)
        assert listed["label"] == "Skip the approval on these going forward"
        assert all(r["state"] == ("ask each time" if r["built"] else "always asked") for r in listed["approvals"])
        out = c.ok("POST", "/api/approvals", {"type": "memory.forget", "skip": True})
        row = next(r for r in out["approvals"] if r["type"] == "memory.forget")
        assert row["skip"] is True and row["surface"] == "console" and row["state"].endswith("on the console")
        assert row["label"].endswith("(what it allows cannot be undone)")
        assert c.post("/api/approvals", {"type": "action.continue", "skip": True})[0] == 400   # not offered
        assert c.post("/api/approvals", {"type": "no.such", "skip": True})[0] == 400
        assert c.post("/api/approvals", {"type": "memory.forget", "skip": "yes"})[0] == 400
        assert c.post("/api/approvals", {"type": "memory.forget", "skip": True, "by": "pocket"})[0] == 400
        out = c.ok("POST", "/api/approvals", {"type": "memory.forget", "skip": False})
        assert next(r for r in out["approvals"] if r["type"] == "memory.forget")["state"] == "ask each time"
    finally:
        stop_console(c)


def test_a_question_carries_the_option_and_answering_with_it_skips_the_next_one(tmp_path):
    path = tmp_path / "individual.sqlite"
    with closing(store.create(path, T0)) as db:
        old = knowledge.assert_fact(db, METRIC, T0)
        new = knowledge.assert_fact(db, IMPERIAL, T0 + 1)
        proposed = scheduler.monitor_add(db, "numpy releases", T0 + 2, interval=7200, authorized_by=PHONE)
    c = start_console(path, None, worker=False)
    try:
        q, phone = c.ok("GET", "/api/pending")
        assert phone["id"] == proposed["pending_id"] and "approval" not in phone    # a phone's: always asked
        assert q["approval"] == {"type": "knowledge.replace", "name": "Replace what you said before",
                                 "label": "Skip the approval on these going forward (what it allows cannot be undone)"}
        done = c.ok("POST", f"/api/pending/{q['id']}/resolve", {"resolution": "Approved by the owner", "confirm": True,
                                                               "skip_forward": True})
        assert done["web"] == {"kind": "replaces", "id": new["id"], "replaced": old["id"], "status": "superseded"}
        assert c.post(f"/api/pending/{q['id']}/resolve", {"resolution": "x", "skip_forward": "yes"})[0] == 400
        assert c.post(f"/api/pending/{phone['id']}/resolve", {"resolution": "ok", "confirm": True,
                                                              "skip_forward": True})[0] == 400
        with closing(store.connect(path)) as db:
            assert approvals.skipped(db, "knowledge.replace")["surface"] == "console"
            third = knowledge.assert_fact(db, NAUTICAL, T0 + 20)
            assert knowledge.row(db, new["id"])["superseded_by"] == third["id"]
        assert [r["id"] for r in c.ok("GET", "/api/pending")] == [phone["id"]]        # nothing else to ask
        answered = [r for r in c.ok("GET", "/api/pending?all=1") if r["scope"] == f"web:replaces:{third['id']}:{new['id']}"]
        assert answered[0]["resolution"] == "allowed by your standing choice (replace what you said before)"
        assert "approval" not in answered[0]
        c.ok("POST", "/api/approvals", {"type": "knowledge.replace", "skip": False})
        with closing(store.connect(path)) as db:
            fourth = knowledge.assert_fact(db, "Project Atlas reports use astronomical units", T0 + 30)
            assert knowledge.row(db, third["id"])["superseded_by"] is None
        q4 = next(r for r in c.ok("GET", "/api/pending") if r["scope"] == f"web:replaces:{fourth['id']}:{third['id']}")
        assert q4["approval"]["type"] == "knowledge.replace"
    finally:
        stop_console(c)

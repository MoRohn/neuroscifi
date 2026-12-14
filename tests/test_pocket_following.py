"""Read-only following for devices paired as the owner's own (V1 P-e, spec 5.6; the brief: "a phone can follow
permitted work without inheriting the owner console's action privileges"), and the continuation Pocket's line offers
(V1 P-b, research_resume). The owner marks a pairing family with `nsf pocket own LABEL`; its devices then list and
read every task a person asked for (the resume resolver's candidates: console, command line, other devices), and any
action on a task of another surface is 403 "read_only" and changes nothing. A device not marked sees its family's
own tasks only (404 for the others), as before. Typed "pick up where we stopped" and the offer on load see the same
tasks as the listing."""
from contextlib import closing
import time

import pytest

from neuroscifi.instance import store
from neuroscifi.pocket import server as bridge
from neuroscifi.webcortex import knowledge, orchestrator, whatif
from test_pocket_research import QUESTION, Spark, submit

CONSOLE_ASK = "What is the latest Heron release?"


@pytest.fixture
def spark(tmp_path):
    s = Spark(tmp_path)
    yield s
    s.close()


@pytest.fixture
def phones(spark):
    """The owner's phone (paired by invitation), an unrelated pairing, and a task the owner asked on the console."""
    status, mine = spark.req("pair", {"code": "invite"})
    assert status == 201
    other = spark.server.store.pair()
    with spark.owner() as db:
        console = orchestrator.submit(db, CONSOLE_ASK, time.time(), origin="console")
    return mine["key"], other, console["id"]


def mark(spark, token, on=True):
    assert spark.server.store.own(spark.server.store.label(token), on=on) is True


def state_of(spark, task_id):
    with spark.owner() as db:
        return db.execute("SELECT status, cancel_requested, updated_at FROM web_tasks WHERE id=?", (task_id,)).fetchone()


def test_an_unmarked_device_sees_only_its_own_family(spark, phones):
    mine, _, console = phones
    assert spark.req("research_list", {}, mine)[1]["tasks"] == []
    assert spark.req("research_get", {"id": console}, mine)[0] == 404
    assert spark.req("research_cancel", {"id": console}, mine)[0] == 404      # not revealed, as before


def test_the_owners_own_device_lists_and_reads_the_console_task(spark, phones):
    mine, other, console = phones
    own_task = submit(spark, mine, QUESTION)[1]["id"]
    mark(spark, mine)
    listed = spark.req("research_list", {}, mine)[1]["tasks"]
    assert [t["id"] for t in listed] == [own_task, console]                   # newest first
    assert listed[1]["followed"] is True and "followed" not in listed[0]
    status, read = spark.req("research_get", {"id": console}, mine)
    assert status == 200 and read["objective"] == CONSOLE_ASK and read["followed"] is True
    assert spark.req("research_evidence", {"id": console}, mine)[0] == 200
    # the control: a pairing the owner did not mark still sees nothing of the owner's
    assert spark.req("research_list", {}, other)[1]["tasks"] == []
    assert spark.req("research_get", {"id": console}, other)[0] == 404


@pytest.mark.parametrize("route,body", [("research_cancel", {}), ("research_continue", {}),
                                        ("research_session", {"action": "take"}),
                                        ("research_session", {"action": "release"})])
def test_any_action_on_a_followed_task_is_403_and_changes_nothing(spark, phones, route, body):
    mine, _, console = phones
    mark(spark, mine)
    before = state_of(spark, console)
    status, reply = spark.req(route, {"id": console, **body}, mine)
    assert (status, reply) == (403, {"error": "read_only"})
    assert state_of(spark, console) == before
    with spark.owner() as db:
        assert db.execute("SELECT count(*) FROM web_tasks").fetchone()[0] == 1   # nothing was queued


def test_the_device_still_cancels_its_own_question(spark, phones):
    """The irrelevant input: being marked changes nothing about the family's own work."""
    mine, _, _ = phones
    mark(spark, mine)
    own_task = submit(spark, mine, QUESTION)[1]["id"]
    status, reply = spark.req("research_cancel", {"id": own_task}, mine)
    assert status == 200 and reply["id"] == own_task


def test_unmarking_and_erasing_end_the_following(spark, phones):
    mine, _, console = phones
    mark(spark, mine)
    assert spark.req("research_get", {"id": console}, mine)[0] == 200
    mark(spark, mine, on=False)
    assert spark.req("research_get", {"id": console}, mine)[0] == 404
    mark(spark, mine)
    spark.server.store.erase(spark.server.store.label(mine))
    spark.server.store.sweep()
    with closing(bridge.connect(spark.server.store.path)) as db:
        assert db.execute("SELECT count(*) FROM own_families").fetchone()[0] == 0


def test_the_offer_and_typed_pick_up_see_the_same_tasks_as_the_listing(spark, phones):
    mine, other, console = phones
    # not marked: the family's own work only; it has none
    out = spark.req("research_resume", {}, mine)[1]
    assert out["task_id"] is None and out["card"] is None and out["active_project"] is None
    mark(spark, mine)
    offered = spark.req("research_resume", {}, mine)[1]
    assert offered["kind"] == "resume" and offered["task_id"] == console
    assert offered["card"]["goal"]["objective"] == CONSOLE_ASK
    assert offered["followed"] is True                     # another surface's task: the page offers no action on it
    status, typed = submit(spark, mine, "Pick up where we stopped")
    assert status == 200 and typed["kind"] == "resume" and typed["task_id"] == console and typed["followed"] is True
    with spark.owner() as db:
        assert db.execute("SELECT count(*) FROM web_tasks").fetchone()[0] == 1       # a card, nothing queued
    # the unmarked pairing: its own family only
    assert spark.req("research_resume", {}, other)[1]["task_id"] is None
    assert spark.req("research_resume", {"id": console}, other)[0] == 404
    assert spark.req("research_resume", {"x": 1}, mine)[0] == 400
    # the control: the device's own question is not marked followed
    own_task = submit(spark, mine, QUESTION)[1]["id"]
    picked = spark.req("research_resume", {"id": own_task}, mine)[1]
    assert picked["task_id"] == own_task and "followed" not in picked


def test_the_owner_marks_a_device_from_the_command_line(spark, phones, capsys):
    mine, _, _ = phones
    label = spark.server.store.label(mine)
    bridge.main(["--db", str(spark.server.store.path), "--own", label])
    assert "follow all your tasks and reports, read-only" in capsys.readouterr().out
    assert spark.server.store.is_own(spark.server.store.family(mine))
    bridge.main(["--db", str(spark.server.store.path), "--not-own", label])
    assert not spark.server.store.is_own(spark.server.store.family(mine))
    with pytest.raises(SystemExit):
        bridge.main(["--db", str(spark.server.store.path), "--own", "no-such-device"])


# ---- the calculation (V1 K11, P-d): read only, and only on the owner's own devices ------------------------------------

def kept_calculation(spark, task_id, name):
    """The owner's kept calculation on the task (shipped 4 January 2027, 12 days in transit instead of the recorded 9).
    `name`: a word that keeps each task's facts apart (no digits: a figure is read from the sentence)."""
    with spark.owner() as db:
        ids = [knowledge.assert_fact(db, s, time.time())["id"] for s in (
            f"The {name} report ships on 4 January 2027.", f"The {name} courier needs 9 days.")]
        with store.write(db):
            db.executemany("INSERT INTO web_task_premises(task_id, knowledge_id, relation) VALUES(?,?,'used')",
                           [(task_id, i) for i in ids])
        return whatif.calculate(db, task_id, figures={"ships": f"k:{ids[0]}", "transit": f"k:{ids[1]}"},
                                result="ships + transit", change={"transit": "12 days"}, keep=True,
                                now=time.time())["calculation"]


def test_the_owners_own_device_reads_the_kept_calculation_and_cannot_ask_again(spark, phones):
    mine, other, console = phones
    own_task = submit(spark, mine, QUESTION)[1]["id"]
    on_console, on_phone = kept_calculation(spark, console, "Atlas"), kept_calculation(spark, own_task, "Borealis")
    assert on_console["result"] == {"value": "2027-01-16", "unit": "date"}     # 4 January + 12 days
    # not marked: the family's own task reads as before, without the owner's calculation
    assert "calculation" not in spark.req("research_get", {"id": own_task}, mine)[1]
    mark(spark, mine)
    assert spark.req("research_get", {"id": console}, mine)[1]["calculation"] == on_console
    assert spark.req("research_get", {"id": own_task}, mine)[1]["calculation"] == on_phone
    # Pocket has no request to ask again or to keep: the form is read only there
    assert spark.req("research_whatif", {"id": console, "assumptions": []}, mine)[0] == 404
    assert "calculation" not in spark.req("research_get", {"id": console}, other)[1]   # 404: not the other's

"""v1 fix lane F1 (security review MEDIUM-1, LOW-1): what a paired phone reads of the owner.

MEDIUM-1: a phone not marked as the owner's gets no knowledge row or statement in a resume card (research_resume, or
"pick up where we stopped" typed) and the "which project" question without the statements; and an answer that queues
nothing (a card, one question back) has its own bounded hourly count (ANSWERS_PER_HOUR), apart from the queued
questions (lane w1: a resume spends none of the ten), so the reads cannot be probed without limit.
LOW-1: an owner-marked phone follows the owner's tasks, never another phone family's; and a device linked into a
marked family later does not inherit the mark: linking clears it, and the owner marks the family again."""
from contextlib import closing
import time
from types import SimpleNamespace

import pytest

from neuroscifi.pocket import server as bridge
from neuroscifi.webcortex import evolution, orchestrator
from test_pocket_research import QUESTION, Spark, submit

STATEMENT = "The Atlas report deadline is 14 March 2027."
ASK = "When is the Atlas report deadline?"
CONSOLE_ASK = "What is the latest Heron release?"


@pytest.fixture
def spark(tmp_path):
    s = Spark(tmp_path)
    yield s
    s.close()


@pytest.fixture
def phone(spark):
    status, mine = spark.req("pair", {"code": "invite"})
    assert status == 201
    return mine["key"]


def mark(spark, token, on=True):
    assert spark.server.store.own(spark.server.store.label(token), on=on) is True


def test_f1_an_unmarked_phone_reads_no_knowledge_in_its_own_tasks_card(spark, phone):
    with spark.owner() as db:                       # the owner's accepted knowledge of project atlas
        evolution._cli_assert(db, SimpleNamespace(statement=STATEMENT, note=None, project="atlas", standing=False),
                              time.time())
    status, task = submit(spark, phone, f"for project atlas: {ASK}", mode="quick_lookup")
    assert status == 201
    status, card = spark.req("research_resume", {"id": task["id"]}, phone)
    assert status == 200 and card["task_id"] == task["id"] and STATEMENT not in str(card)
    assert card["card"]["accepted_constraints"] == [] and "accepted_constraints" in card["card"]["uncertain"]
    status, typed = submit(spark, phone, "Pick up where we stopped")
    assert status == 200 and typed["kind"] == "resume" and STATEMENT not in str(typed)
    mark(spark, phone)                                                           # control: the owner's own phone
    status, card = spark.req("research_resume", {"id": task["id"]}, phone)
    assert status == 200 and [k["statement"] for k in card["card"]["accepted_constraints"]] == [STATEMENT]


def test_f1_answers_that_queue_nothing_have_their_own_hourly_limit(spark, phone):
    other = spark.server.store.pair()
    for _ in range(bridge.ANSWERS_PER_HOUR):
        status, card = submit(spark, phone, "Pick up where we stopped")
        assert status == 200 and card["kind"] == "resume"
    assert submit(spark, phone, "Pick up where we stopped")[0] == 429             # the probe stops
    with closing(bridge.connect(spark.server.store.path)) as db:
        assert db.execute("SELECT count(*) FROM submissions").fetchone()[0] == 0    # none of the queued ten spent
    assert submit(spark, other, "Pick up where we stopped")[0] == 200            # control: another family
    assert submit(spark, other, "Zephyr compiler question", mode="quick_lookup")[0] == 201
    later = bridge.Store(spark.server.store.path, clock=lambda: time.time() + 3601)      # an hour on: they expire
    later.sweep()
    with closing(bridge.connect(spark.server.store.path)) as db:
        assert db.execute("SELECT count(*) FROM answers").fetchone()[0] == 0


def test_f1_an_owner_marked_phone_never_follows_another_phone_familys_task(spark, phone):
    other = spark.server.store.pair()
    theirs = submit(spark, other, QUESTION)[1]["id"]               # another phone family's question
    with spark.owner() as db:
        console = orchestrator.submit(db, CONSOLE_ASK, time.time(), origin="console")["id"]
    mark(spark, phone)
    listed = [t["id"] for t in spark.req("research_list", {}, phone)[1]["tasks"]]
    assert theirs not in listed and console in listed                         # control: the owner's own task
    assert spark.req("research_get", {"id": theirs}, phone)[0] == 404
    assert spark.req("research_evidence", {"id": theirs}, phone)[0] == 404
    assert spark.req("research_resume", {"id": theirs}, phone)[0] == 404
    with spark.owner() as db:                       # their question is the only open work: never offered here
        db.execute("UPDATE web_tasks SET status='failed' WHERE id=?", (theirs,))
        db.execute("UPDATE web_tasks SET status='completed' WHERE id=?", (console,))
        db.commit()
    assert spark.req("research_resume", {}, phone)[1]["task_id"] == console
    assert submit(spark, phone, "Pick up where we stopped")[1]["task_id"] == console
    assert spark.req("research_get", {"id": theirs}, other)[0] == 200          # control: their own device reads it


def test_f1_a_device_linked_into_a_marked_family_does_not_inherit_the_mark(spark, phone):
    with spark.owner() as db:
        console = orchestrator.submit(db, CONSOLE_ASK, time.time(), origin="console")["id"]
    mark(spark, phone)
    assert spark.req("research_get", {"id": console}, phone)[0] == 200
    status, link = spark.req("link", {}, phone)
    assert status == 201
    status, linked = spark.req("pair", {"code": link["code"]})
    assert status == 201
    assert not spark.server.store.is_own(spark.server.store.family(phone))     # linking cleared the mark
    for device in (linked["key"], phone):
        assert spark.req("research_get", {"id": console}, device)[0] == 404
    mark(spark, linked["key"])                                                  # the owner marks it again
    assert spark.req("research_get", {"id": console}, linked["key"])[0] == 200

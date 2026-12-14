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
from neuroscifi.webcortex import evolution
from test_pocket_research import Spark, submit

STATEMENT = "The Atlas report deadline is 14 March 2027."
ASK = "When is the Atlas report deadline?"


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

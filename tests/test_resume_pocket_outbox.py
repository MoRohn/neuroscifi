"""V1 K13 (spec 5.5; brief 2 "prove continuity after ... a device reconnect"; "test restore and offline reconnection"):
a Pocket device that lost the Spark and comes back, and its offline outbox, which sends what was written meanwhile
with a request key and sends it again when a reply is lost, are answered by k2's resume resolver through the real
HTTP route: the same task every time, no duplicate task, nothing of the other project or family."""
from contextlib import closing
import json
import time
import uuid

import pytest

from neuroscifi.pocket import server as bridge
from test_pocket_research import QUESTION, Spark, submit

ATLAS2 = "What is the latest version of the Heron toolkit?"


@pytest.fixture
def spark(tmp_path):
    s = Spark(tmp_path)
    yield s
    s.close()


@pytest.fixture
def devices(spark):
    """Phone A paired by invitation, tablet B of the same family, unrelated C."""
    status, a = spark.req("pair", {"code": "invite"})
    assert status == 201
    b = spark.req("pair", {"code": spark.req("link", {}, a["key"])[1]["code"]})[1]["key"]
    return a["key"], b, spark.server.store.pair()


def count(spark):
    with spark.owner() as db:
        return db.execute("SELECT count(*) FROM web_tasks").fetchone()[0]


def without_time(answer):
    return {k: v for k, v in answer.items() if k != "card"} | {"card": {k: v for k, v in answer["card"].items()
                                                                        if k != "as_of"}}


def test_a_reconnected_pocket_and_its_outbox_resume_the_same_task_once(spark, devices):
    a, b, c = devices
    key = str(uuid.uuid4())
    status, first = submit(spark, a, f"for project Atlas: {QUESTION}", request=key)
    assert status == 201
    assert submit(spark, a, f"for project Atlas: {QUESTION}", request=key) == \
        (200, {"id": first["id"], "replayed": True})                  # the outbox resends after a lost reply
    other = submit(spark, a, f"for project Atlas2: {ATLAS2}")[1]["id"]
    with spark.owner() as db, db:                                      # the Spark went away mid-research
        db.execute("UPDATE web_tasks SET status='partial', finished_at=? WHERE id=?", (time.time(), first["id"]))
        db.execute("UPDATE web_tasks SET status='completed', finished_at=? WHERE id=?", (time.time(), other))
    rows = count(spark)
    resume_key = str(uuid.uuid4())                                     # written offline, sent on reconnect,
    answers = [submit(spark, a, "for project Atlas: Pick up where we stopped", request=resume_key)
               for _ in range(3)]                                      # and sent again twice (lost replies)
    assert all(status == 200 for status, _ in answers)
    assert {out["task_id"] for _, out in answers} == {first["id"]} and answers[0][1]["kind"] == "resume"
    assert all(without_time(out) == without_time(answers[0][1]) for _, out in answers)
    status, tablet = submit(spark, b, "Where were we?")                # the family's other device, reconnected
    assert status == 200 and tablet["task_id"] == first["id"]
    assert count(spark) == rows                                        # nothing was queued
    shown = json.dumps([out for _, out in answers] + [tablet])
    assert other not in shown and "Heron" not in shown                 # nothing of the other project
    with closing(bridge.connect(spark.server.store.path)) as db:      # a resume answer holds no outbox record
        assert db.execute("SELECT count(*) FROM outbox_requests WHERE request=?", (resume_key,)).fetchone()[0] == 0
    status, theirs = submit(spark, c, "Pick up where we stopped")      # another family: none of this
    assert status == 200 and theirs["task_id"] is None
    control = submit(spark, a, "for project Atlas2: Pick up where we stopped")[1]
    assert control["task_id"] == other                                 # control: the other project, its own task
